"""Feeds Home Assistant state changes into the room engine and tells the entities about changes."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from homeassistant.components.binary_sensor import BinarySensorDeviceClass
from homeassistant.components.media_player import MediaPlayerState
from homeassistant.const import STATE_HOME, STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import CALLBACK_TYPE, CoreState, Event, EventStateChangedData, HomeAssistant, State, callback
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval
from homeassistant.helpers.start import async_at_started
from homeassistant.util import dt as dt_util

from .const import (
    CONF_AREA,
    CONF_DOORS,
    CONF_MEDIA,
    CONF_MOTION,
    CONF_NEIGHBORS,
    ENTITY_KEYS,
    CONF_PERSON,
    CONF_PHONES,
    CONF_SCANNERS,
    DOMAIN,
    ASLEEP_SECONDS,
    TICK_SECONDS,
)
from .engine import RoomEngine

GONE = (STATE_UNAVAILABLE, STATE_UNKNOWN)
# paused: usually still on the couch; buffering: playing with a slow stream
PLAYING = (MediaPlayerState.PLAYING, MediaPlayerState.PAUSED, MediaPlayerState.BUFFERING)
ASLEEP = timedelta(seconds=ASLEEP_SECONDS)


def monotonic() -> float:
    """Engine clock; a module function so tests can move time."""
    return time.monotonic()


@dataclass(frozen=True)
class Snapshot:
    room: str | None
    reason: str | None
    via: tuple[str, ...]
    candidate: str | None
    changed: datetime | None
    stuck: tuple[str, ...]


class RoomTracker:
    """One per config entry: one person, the rooms from the subentries."""

    def __init__(
        self, hass: HomeAssistant, entry_id: str, person: str, rooms: list[dict], phone_tracker: str | None = None
    ) -> None:
        self.hass = hass
        self.entry_id = entry_id
        self.person = person
        self.rooms = [r[CONF_AREA] for r in rooms]
        # A neighbour without a room of its own never has activity, so it could not be a stepping stone anyway.
        graph: dict[str, set[str]] = {r[CONF_AREA]: set(r.get(CONF_NEIGHBORS, [])) & set(self.rooms) for r in rooms}
        self.engine = RoomEngine(graph)
        self.areas = sorted(self.engine.neighbors)  # every room of the graph, also neighbours without sensors
        self._kind: dict[str, tuple[str, str]] = {}  # entity_id -> (kind, area)
        for room in rooms:
            for kind in ENTITY_KEYS:
                for entity_id in room.get(kind, []):
                    self._kind[entity_id] = (kind, room[CONF_AREA])
        # Bluetooth tracker (Private BLE Device): its 'source' attribute names the nearest scanner.
        self.phone_tracker = phone_tracker
        self._scanner_room: dict[str, str] = {}
        devices = dr.async_get(hass)
        for room in rooms:
            for device_id in room.get(CONF_SCANNERS, []):
                if (device := devices.async_get(device_id)) is not None:
                    for kind, address in device.connections:
                        if kind in (dr.CONNECTION_BLUETOOTH, dr.CONNECTION_NETWORK_MAC):
                            self._scanner_room[address.upper()] = room[CONF_AREA]
        self._bt_room: str | None = None
        self.watched = [*self._kind, self.person, *([phone_tracker] if phone_tracker else [])]
        self._listeners: list[Callable[[], None]] = []
        self._changed: datetime | None = None
        self._reported: set[str] = set()
        self.snapshot = self._snapshot()

    # --- lifecycle ------------------------------------------------------------------------------

    @callback
    def start(self) -> CALLBACK_TYPE:
        """Read the current states, then follow changes. Returns the stop callback."""
        now = monotonic()
        person = self.hass.states.get(self.person)
        away = person is not None and person.state not in GONE and person.state != STATE_HOME
        self._person_seen = person is not None and person.state not in GONE
        if away:  # away since before the start: no away_delay, and no sensor sets a first room
            self.engine.home(False, now - self.engine.settings.away_delay)
        elif self._person_seen:
            self.engine.home(True, now)
        # Sensors already on: the newest one that does not look stuck sets the first room (the newest at all if every
        # one is old, like a radar at the desk before a reload); the others only count as on.
        utc = dt_util.utcnow()
        on = {
            e: now - max(0.0, (utc - s.last_changed).total_seconds())
            for e in self._kind
            if self._kind[e][0] not in (CONF_DOORS, CONF_MEDIA)
            and (s := self.hass.states.get(e)) is not None
            and s.state == STATE_ON
        }
        motion = [e for e in on if self._kind[e][0] == CONF_MOTION]  # a phone signal never sets a room
        fresh = [e for e in motion if now - on[e] < self.engine.settings.stuck_after]
        # away: no first room, not even one the tick would clear again; leaving it would make a hanging sensor look fresh
        first = None if away else max(fresh or motion, key=on.__getitem__, default=None)
        for entity_id, since in on.items():
            if entity_id != first:
                kind, area = self._kind[entity_id]
                self.engine.seen_on(area, entity_id, since, kind == CONF_PHONES)
        if first is not None:
            self._resume(first, on[first])
        for entity_id, (kind, area) in self._kind.items():
            if kind == CONF_MEDIA and (s := self.hass.states.get(entity_id)) is not None and s.state in PLAYING:
                self.engine.media(area, entity_id, True)
        if self.phone_tracker:  # where the phone already is: a signal that is on, not a fresh edge
            self._bt_room = self._scanner_of(self.hass.states.get(self.phone_tracker))
            if self._bt_room is not None:
                self.engine.seen_on(self._bt_room, self.phone_tracker, now, True)
        if away:
            self.engine.tick(now)
        unsubs = [
            async_track_state_change_event(self.hass, self.watched, self._on_state),
            async_track_time_interval(self.hass, self._on_tick, timedelta(seconds=TICK_SECONDS)),
            async_at_started(self.hass, self.report_missing),  # not before every integration had its turn
        ]
        self._publish()

        @callback
        def stop() -> None:
            for unsub in unsubs:
                unsub()
            for entity_id in self._reported:
                ir.async_delete_issue(self.hass, DOMAIN, self._issue_id(entity_id))
            ir.async_delete_issue(self.hass, DOMAIN, f"missing_{self.entry_id}")

        return stop

    @callback
    def add_listener(self, listener: Callable[[], None]) -> CALLBACK_TYPE:
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    def area_name(self, area_id: str | None) -> str | None:
        if area_id is None:
            return None
        area = ar.async_get(self.hass).async_get_area(area_id)
        return area.name if area else area_id

    # --- events ---------------------------------------------------------------------------------

    @callback
    def _on_state(self, event: Event[EventStateChangedData]) -> None:
        entity_id = event.data["entity_id"]
        new: State | None = event.data["new_state"]
        old: State | None = event.data["old_state"]
        now = monotonic()
        # an entity went away or is back; during startup async_at_started does the check
        if (new is None or old is None) and self.hass.state is CoreState.running:
            self.report_missing()
        if entity_id == self.person:
            if new is not None and new.state not in GONE:
                # turning up as not home for the first time since the start is no leaving: no away_delay. Later an
                # unknown in between changes nothing, zones flap and away_delay is there for that.
                late = new.state != STATE_HOME and not self._person_seen
                self._person_seen = True
                self.engine.home(new.state == STATE_HOME, now - self.engine.settings.away_delay if late else now)
                self.engine.tick(now)
            self._publish()
            return
        if entity_id == self.phone_tracker:
            self._on_bt(new, now)
            self._publish()
            return
        kind, area = self._kind[entity_id]
        if new is None or new.state in GONE:
            self.engine.forget(entity_id)
        elif kind == CONF_MEDIA:
            self.engine.media(area, entity_id, new.state in PLAYING)
        elif old is None or old.state in GONE:
            if new.state != STATE_ON:
                pass
            elif (
                kind == CONF_MOTION
                and old is not None
                and new.attributes.get("device_class") == BinarySensorDeviceClass.MOTION  # PIRs sleep, radars do not
                and dt_util.utcnow() - old.last_changed > ASLEEP
            ):
                self.engine.motion(area, entity_id, True, now)  # a sleeping sensor woke up by motion
            else:
                self._resume(entity_id, now)  # restart or a short dropout: no step
        elif kind == CONF_MOTION:
            self.engine.motion(area, entity_id, new.state == STATE_ON, now)
        elif kind == CONF_PHONES:
            self.engine.phone(area, entity_id, new.state == STATE_ON, now)
        elif old.state != new.state:
            self.engine.door(area, new.state != STATE_ON, now, entity_id)
        self._publish()

    def _resume(self, entity_id: str, since: float) -> None:
        """A sensor turns up on without a real edge (at start, back from unavailable). While there is no room yet it
        sets the first one; otherwise it only counts as on."""
        kind, area = self._kind[entity_id]
        if kind == CONF_DOORS:
            return
        phone = kind == CONF_PHONES
        if self.engine.room is None:
            if phone:
                self.engine.phone(area, entity_id, True, since)
            else:
                self.engine.motion(area, entity_id, True, since)
        else:
            self.engine.seen_on(area, entity_id, since, phone)

    @callback
    def report_missing(self, _: HomeAssistant | None = None) -> None:
        """A watched entity that neither has a state nor is registered was deleted: without a repair issue its room
        would just fall silent."""
        registry = er.async_get(self.hass)
        missing = sorted(e for e in self.watched if self.hass.states.get(e) is None and registry.async_get(e) is None)
        if missing:
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                f"missing_{self.entry_id}",
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key="missing_entity",
                translation_placeholders={"entities": ", ".join(missing)},
            )
        else:
            ir.async_delete_issue(self.hass, DOMAIN, f"missing_{self.entry_id}")

    def _scanner_of(self, state: State | None) -> str | None:
        """The room whose scanner hears the phone best."""
        if state is None or state.state != STATE_HOME:
            return None
        return self._scanner_room.get(str(state.attributes.get("source", "")).upper())

    def _on_bt(self, state: State | None, now: float) -> None:
        """The room whose scanner hears the phone best gets the phone signal, the one before loses it."""
        room = self._scanner_of(state)
        if room == self._bt_room:
            return
        assert self.phone_tracker is not None
        if self._bt_room is not None:
            self.engine.phone(self._bt_room, self.phone_tracker, False, now)
        if room is not None:
            self.engine.phone(room, self.phone_tracker, True, now)
        self._bt_room = room

    @callback
    def _on_tick(self, _: datetime) -> None:
        self.engine.tick(monotonic())
        self._publish()

    # --- output ---------------------------------------------------------------------------------

    def _snapshot(self) -> Snapshot:
        eng = self.engine
        stuck = tuple(sensor for _, sensor in eng.stuck_sensors(monotonic()))
        return Snapshot(
            eng.room, eng.reason, eng.via, eng.candidate.room if eng.candidate else None, self._changed, stuck
        )

    @callback
    def _publish(self) -> None:
        before = self.snapshot
        if self.engine.room != before.room:
            self._changed = dt_util.utcnow()
        self.snapshot = self._snapshot()
        eng = self.engine  # the attribute lists a sensor once the engine skips it, the repair issue comes later
        report = set(eng.report_sensors(monotonic()))
        if eng.room is None:  # away or unknown: nothing new, but leaving home repairs nothing either
            report = {sensor for sensor in self._reported if eng.is_on(sensor)}
        self._report_stuck(report)
        if self.snapshot != before:
            for listener in list(self._listeners):
                listener()

    def _issue_id(self, entity_id: str) -> str:
        return f"stuck_{self.entry_id}_{entity_id}"

    def _report_stuck(self, stuck: set[str]) -> None:
        for entity_id in stuck - self._reported:
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                self._issue_id(entity_id),
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key="stuck_sensor",
                translation_placeholders={"entity_id": entity_id},
            )
        for entity_id in self._reported - stuck:
            ir.async_delete_issue(self.hass, DOMAIN, self._issue_id(entity_id))
        self._reported = stuck
