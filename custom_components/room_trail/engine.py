"""Which room one person is in, from activity events and a graph of adjacent rooms.

No Home Assistant imports: the integration feeds events in, tools/replay.py feeds recorded history.
Times are seconds (any monotonic clock); calls must come in time order.

Contract for the caller:
- motion(on=True/False) for real state changes only; a sensor already on at start may be fed as on.
- forget(sensor) when a sensor turns unavailable/unknown: it leaves the on-sets, no time stamp, no edge.
- door(closed=True/False) for every real change of a door contact.
- media(on=True/False) when a media player of a room starts or stops playing (paused and buffering count as playing).
- action() when somebody used something in a room by hand (a computer, resuming a paused player).
- restore() at most once, before anything else; settle() once all sensors had the chance to report back.
- tick() regularly (a few seconds) so time rules fire without events.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

# Reasons a room was chosen, kept as short codes so the integration can translate them.
REASON_FIRST = "first"  # first activity after start or after coming home
REASON_PATH = "path"  # current room, a neighbour, or reachable over recently active rooms
REASON_CANDIDATE = "candidate"  # unreachable room confirmed by a second sign
REASON_PHONE = "phone"  # phone near a reachable room
REASON_PHONE_RETURN = "phone_return"  # current room quiet, phone near a neighbour
REASON_ACTION = "action"  # used something by hand in a room that has a second sign of the person
REASON_AWAY = "away"  # nobody home
REASON_RESTORED = "restored"  # the room from before a restart, no sign since


@dataclass(frozen=True)
class Settings:
    """Time windows in seconds."""

    trail_window: float = 120.0
    pending_window: float = 180.0
    phone_return: float = 60.0
    away_delay: float = 120.0
    # the room just left may echo for this long (radar fading time, a fan heater in front of a PIR)
    trailing_block: float = 75.0
    stuck_after: float = 1800.0  # on this long while the person is elsewhere: the sensor hangs
    # on this long since the person was last in the room: worth a repair issue; battery PIRs often lose an off for a while
    report_after: float = 10800.0


@dataclass
class Candidate:
    room: str
    since: float
    source: str


@dataclass(frozen=True)
class Note:
    """Activity while the restored room is held."""

    at: float
    room: str
    source: str
    closed: bool | None = None  # only for doors
    step: bool = True


@dataclass
class RoomEngine:
    """Tracks the room of a single person.

    neighbors: room -> adjacent rooms; the graph is made symmetric.
    """

    neighbors: dict[str, set[str]]
    settings: Settings = field(default_factory=Settings)
    room: str | None = None
    since: float | None = None
    reason: str | None = None
    via: tuple[str, ...] = ()
    candidate: Candidate | None = None

    def __post_init__(self) -> None:
        graph: dict[str, set[str]] = {}
        for room, adjacent in self.neighbors.items():
            graph.setdefault(room, set())
            for other in adjacent:
                if other == room:
                    continue
                graph[room].add(other)
                graph.setdefault(other, set()).add(room)
        self.neighbors = graph
        self._last_active: dict[str, float] = {}
        self._last_start: dict[str, float] = {}  # last rising edge, the only thing that counts as a step
        self._motion_on: dict[str, dict[str, float]] = {}  # room -> sensor -> on since
        self._left: dict[str, float] = {}  # room -> when the person last left it
        self._phone_on: dict[str, set[str]] = {}
        self._phone_start: dict[str, float] = {}
        self._media_on: dict[str, set[str]] = {}
        self._home = True
        self._away_since: float | None = None
        self.held = False  # restored, settle() is still to come
        self._noted: list[Note] = []  # activity while held
        self._unproven_until = float("-inf")

    # --- inputs ---------------------------------------------------------------------------------

    def motion(self, room: str, sensor: str, on: bool, now: float) -> None:
        """A motion/occupancy sensor of a room changed. Each rising edge is activity, the on state keeps
        the room busy."""
        sensors = self._motion_on.setdefault(room, {})
        if on:
            # every sensor's rising edge is a step, even if another sensor of the room is still on
            if sensor not in sensors:
                sensors[sensor] = now
                self.activity(room, now, sensor)
        elif sensors.pop(sensor, None) is not None:
            self._last_active[room] = now

    def seen_on(self, room: str, sensor: str, since: float, phone: bool = False) -> None:
        """A sensor is on without a fresh edge (back from unavailable, on since long before a start): it keeps
        its room busy or shows the phone there, but it is no step."""
        if phone:
            self._phone_on.setdefault(room, set()).add(sensor)
        else:
            self._motion_on.setdefault(room, {}).setdefault(sensor, since)

    def restore(self, room: str | None, now: float) -> None:
        """Start with the room from before a restart (None: the person was away) and hold it until settle(): while
        the sensors come back one by one, everything is only noted, apart from the person being away."""
        self._set(room, now, REASON_AWAY if room is None else REASON_RESTORED)
        self.held = True

    def turned_up(self, room: str, sensor: str, since: float) -> None:
        """While held: a motion sensor is back and on. It may be on for any reason, so it is weaker than a step."""
        self.seen_on(room, sensor, since)
        if not self._away_active(since):
            self._noted.append(Note(since, room, sensor, step=False))

    def settle(self, now: float, old: set[str] | frozenset[str] = frozenset()) -> None:
        """The sensors are back: decide what the notes mean. old: sensors on since before the restart.

        If something in the restored room speaks for the person, the steps count by the normal rules. If nothing
        does, they walked while nothing was listening and the way may have gaps: the latest note wins."""
        self.held = False
        notes, self._noted = self._noted, []
        if self._away_active(now):
            return
        if self.room is None:
            if self._home:  # came home during the restart; a sensor may have turned on before the person did
                fresh = [Note(t, r, s) for r, on in self._motion_on.items() for s, t in on.items() if s not in old]
                if notes or fresh:
                    self._set((notes or sorted(fresh, key=lambda n: n.at))[-1].room, now, REASON_FIRST)
            return
        restored, active = self.room, dict(self._last_active)
        speaks = self._speaks(restored, now)
        self._last_start.clear()  # each note counts with what was known at its time
        for note in notes:
            if not speaks:
                echo = note.at - self._left.get(note.room, float("-inf")) < self.settings.trailing_block
                echo = echo and note.room not in self.neighbors.get(self.room, ())  # a radar behind us, see _path
                if note.room != self.room and not echo and not self._shut_behind(note.room, note.closed, note.at):
                    self._set(note.room, note.at, REASON_FIRST)
                self._last_start[note.room] = note.at
            elif note.step and note.closed is not None:
                self.door(note.room, note.closed, note.at, note.source)
            elif note.step:
                self.activity(note.room, note.at, note.source)
        for room, at in active.items():  # the notes are older than what happened since
            self._last_active[room] = max(at, self._last_active.get(room, at))
        self._expire(now)
        if self.room == restored:
            self._last_active[restored] = now  # its own signals get the full phone_return time
            if not notes and not speaks:
                self._unproven_until = now + self.settings.pending_window

    def _speaks(self, room: str, now: float) -> bool:
        """Something in the room speaks for the person: motion, the phone or a playing media player."""
        return self._busy(room, now) or bool(self._phone_on.get(room) or self._media_on.get(room))

    def unproven(self, now: float) -> bool:
        """The restored room had no sign of the person yet. For a while activity elsewhere then needs no path."""
        return self.room is not None and now <= self._unproven_until and not self._speaks(self.room, now)

    def sensors_on(self) -> set[str]:
        """Motion sensors that count as on."""
        return {sensor for sensors in self._motion_on.values() for sensor in sensors}

    def is_on(self, sensor: str) -> bool:
        """The motion sensor counts as on, hanging or not."""
        return any(sensor in sensors for sensors in self._motion_on.values())

    def forget(self, sensor: str) -> None:
        """A sensor became unavailable or unknown: drop it without counting anything."""
        for motion in self._motion_on.values():
            motion.pop(sensor, None)
        for phones in self._phone_on.values():
            phones.discard(sensor)
        for players in self._media_on.values():
            players.discard(sensor)

    def media(self, room: str, player: str, on: bool) -> None:
        """A media player of a room plays or stopped. It is no activity and never sets a room
        (resuming by hand does, see action()); while one plays in the person's room, they leave it only through a
        confirmed candidate or an action elsewhere."""
        players = self._media_on.setdefault(room, set())
        if on:
            players.add(player)
        else:
            players.discard(player)

    def action(self, room: str, now: float) -> None:
        """Somebody used something in a room by hand. With a single person that beats every sensor elsewhere, needs no
        path and ends the hold of a media player. But such signals also fire on their own (a computer wakes up), so a
        motion sensor or the phone signal of the room has to agree at that moment, otherwise it counts for nothing."""
        self._expire(now)
        if self.held or self._away_active(now) or not (self._busy(room, now) or self._phone_on.get(room)):
            return
        if room == self.room:
            self.activity(room, now)
            return
        self._last_start[room] = self._last_active[room] = now
        self._set(room, now, REASON_ACTION)

    def activity(self, room: str, now: float, source: str = "") -> None:
        """Something happened in a room (motion started, a door moved). source names the sensor."""
        self._expire(now)
        self._last_start[room] = now
        if self._away_active(now):
            self._clear_for_away(now)
            self._last_active[room] = now
            return
        if self.held:
            self._noted.append(Note(now, room, source))
        elif self.room is None or (room != self.room and self.unproven(now)):
            self._set(room, now, REASON_FIRST)
        elif room == self.room:
            self.candidate = None  # the current room is busy, so a candidate elsewhere is not us
            self._unproven_until = float("-inf")
        else:
            via = None if self._anchored() else self._path(room, now)
            if via is not None:
                self._set(room, now, REASON_PATH, via)
            elif self.candidate is not None and self._confirms_candidate(room, source, now):
                self._set(room, now, REASON_CANDIDATE, (self.candidate.room,))
            elif self.candidate is None or self.candidate.room != room:
                self.candidate = Candidate(room, now, source)
        self._last_active[room] = now

    def door(self, room: str, closed: bool, now: float, source: str = "") -> None:
        """A door of a room opened or closed: activity. One exception: closing the door of a room left within
        trailing_block is the person pulling it shut behind them, not a step back."""
        if self.held and not self._away_active(now):
            self._last_start[room] = self._last_active[room] = now
            self._noted.append(Note(now, room, source, closed))
        elif not self._shut_behind(room, closed, now):
            self.activity(room, now, source)

    def _shut_behind(self, room: str, closed: bool | None, now: float) -> bool:
        left = now - self._left.get(room, float("-inf")) < self.settings.trailing_block
        return bool(closed) and left and self.room not in (None, room)

    def phone(self, room: str, sensor: str, on: bool, now: float) -> None:
        """A 'phone is near' signal of a room changed. It never creates a candidate on its own."""
        sensors = self._phone_on.setdefault(room, set())
        was_on = bool(sensors)
        if on:
            sensors.add(sensor)
        else:
            sensors.discard(sensor)
        if not on or was_on:
            return
        self._phone_start[room] = now
        self._expire(now)
        if self._away_active(now):
            self._clear_for_away(now)
            return
        if self.held or self.room is None or room == self.room:
            return
        via = None if self._anchored() else self._path(room, now)
        if via is not None:
            self._set(room, now, REASON_PHONE, via)
        elif (
            not self._anchored()  # anchored, only motion or a door confirms: the node next door may hear the couch
            and self.candidate is not None
            and self.candidate.room == room
            and self._confirms_candidate(room, f"phone:{sensor}", now)
        ):
            self._set(room, now, REASON_CANDIDATE, (room,))

    def home(self, is_home: bool, now: float) -> None:
        """The person entity reports home or not home."""
        if is_home:
            self._home = True
            self._away_since = None
            if self.room is None and not self.held:
                # sensors that went on while still "not home" (late arrival detection) count now
                busy = [r for r in self._motion_on if self._busy(r, now)]
                if busy:
                    room = max(busy, key=lambda r: self._last_start.get(r, float("-inf")))
                    self._set(room, now, REASON_FIRST)
        elif self._home:
            self._home = False
            self._away_since = now
        self.tick(now)

    def tick(self, now: float) -> None:
        """Time-driven rules: away veto, candidate expiry, return to the phone."""
        self._expire(now)
        if self._away_active(now):
            self._clear_for_away(now)
            return
        if self.held or self.room is None or self._phone_on.get(self.room) or self._anchored():
            return
        if now - self._quiet_since(self.room, now) < self.settings.phone_return:
            return
        near = [r for r in self.neighbors.get(self.room, ()) if self._phone_on.get(r)]
        if near:  # several neighbours hear the phone: the one that heard it last wins
            self._set(max(near, key=lambda r: (self._phone_start.get(r, 0.0), r)), now, REASON_PHONE_RETURN)

    # --- rules ----------------------------------------------------------------------------------

    def _path(self, target: str, now: float) -> tuple[str, ...] | None:
        """Rooms walked through from the current room to target, or None if it is out of reach.

        A stepping stone needs activity that started within trail_window and after the current room was
        entered, or a sensor that is still on (a quick return through a hall whose sensor never went off).
        One exception: going back to a room left within trailing_block over a stone that is only still on
        from the way in. That is a radar echoing behind us, not a person."""
        assert self.room is not None
        start = self.room
        if target in self.neighbors.get(start, ()):
            return ()
        cutoff = now - self.settings.trail_window
        if self.since is not None:
            cutoff = max(cutoff, self.since + 1e-6)
        echo = now - self._left.get(target, float("-inf")) < self.settings.trailing_block
        parent: dict[str, str | None] = {start: None}
        queue = deque([start])
        while queue:
            here = queue.popleft()
            for nxt in sorted(self.neighbors.get(here, ())):
                if nxt == target:
                    steps = []
                    node: str | None = here
                    while node is not None and node != start:
                        steps.append(node)
                        node = parent[node]
                    return tuple(reversed(steps))
                stepped = self._last_start.get(nxt, float("-inf")) >= cutoff
                still_on = not echo and self._busy(nxt, now)
                if nxt not in parent and (stepped or still_on):
                    parent[nxt] = here
                    queue.append(nxt)
        return None

    def _anchored(self) -> bool:
        """Media plays in the person's room: no move by path or phone, only a confirmed candidate or action()."""
        return self.room is not None and bool(self._media_on.get(self.room))

    def _confirms_candidate(self, room: str, source: str, now: float) -> bool:
        """A second, independent sign in the candidate room or next to it, while the current room stayed
        quiet and its phone signal is off. The same sensor firing again proves nothing: flapping sensors
        do exactly that."""
        cand = self.candidate
        if cand is None or now <= cand.since:
            return False
        if room == cand.room:
            if source == cand.source:
                return False
        elif room not in self.neighbors.get(cand.room, ()):
            return False
        current = self.room or ""
        # anchored, apart from action() a candidate is the only way out: the room's phone node may still hear the phone next door, and a
        # sign two rooms away proves the walk even while the room's own sensor is still on from leaving
        far = (
            room != cand.room
            and room not in self.neighbors.get(current, ())
            and now - cand.since <= self.settings.trail_window  # a walk, not two stray sensors minutes apart
        )
        if self._phone_on.get(current) and not self._anchored():
            return False
        if self._busy(current, now) and not (self._anchored() and far):
            return False
        return True  # activity in the current room would have dropped the candidate already

    def _expire(self, now: float) -> None:
        if self.candidate and now - self.candidate.since > self.settings.pending_window:
            self.candidate = None

    def _away_active(self, now: float) -> bool:
        return (
            not self._home
            and self._away_since is not None
            and now - self._away_since >= self.settings.away_delay
        )

    def _on_alone(self, room: str, since: float, now: float) -> float:
        """How long a sensor has been on while the person was not in its room: a radar that was on for hours
        next to the person does not hang the moment they step out."""
        return now - max(since, self._left.get(room, float("-inf")))

    def stuck_sensors(self, now: float, limit: float | None = None) -> list[tuple[str, str]]:
        """(room, sensor) of motion sensors on for longer than limit (default stuck_after) while the person
        was not in their room.

        In the person's own room a long on is normal (a radar while sitting). Without a room (away, unknown)
        nothing is reported: a pet or a guest is not a fault."""
        if self.room is None:
            return []
        if limit is None:
            limit = self.settings.stuck_after
        return sorted(
            (room, sensor)
            for room, sensors in self._motion_on.items()
            if room != self.room
            for sensor, since in sensors.items()
            if self._on_alone(room, since, now) >= limit
        )

    def report_sensors(self, now: float) -> list[str]:
        """Hanging sensors worth a repair issue: stuck for report_after."""
        return sorted(sensor for _, sensor in self.stuck_sensors(now, self.settings.report_after))

    def _busy(self, room: str, now: float) -> bool:
        """A motion sensor of the room is on and does not hang (see stuck_sensors)."""
        limit = self.settings.stuck_after
        return any(
            room == self.room or self._on_alone(room, since, now) < limit
            for since in self._motion_on.get(room, {}).values()
            if since <= now  # settle() looks back in time
        )

    def _quiet_since(self, room: str | None, now: float) -> float:
        """Last time the room was busy (now if it still is), but not before it was entered."""
        if room is None:
            return float("-inf")
        busy = now if self._busy(room, now) else self._last_active.get(room, float("-inf"))
        return max(busy, self.since if self.since is not None else float("-inf"))

    def _clear_for_away(self, now: float) -> None:
        self._noted.clear()
        if self.room is not None or self.reason != REASON_AWAY:  # also when away before the first room
            self._set(None, now, REASON_AWAY)

    def _set(self, room: str | None, now: float, reason: str, via: tuple[str, ...] = ()) -> None:
        if room != self.room and self.room is not None:
            self._left[self.room] = now
        self.room, self.since, self.reason, self.via = room, now, reason, via
        self._unproven_until = float("-inf")
        self.candidate = None
