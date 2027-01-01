"""The tracker follows states, entities show the room."""

from __future__ import annotations

from datetime import timedelta

from freezegun import freeze_time
from homeassistant.core import CoreState, HomeAssistant, State
from homeassistant.util import dt as dt_util
from homeassistant.config_entries import ConfigSubentryData
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.restore_state import async_get as restore_data
from pytest_homeassistant.common import (
    MockConfigEntry,
    async_fire_time_changed,
    mock_restore_cache_with_extra_data,
)

from custom_components.room_trail.const import DOMAIN

from .conftest import PERSON, ROOMS, Clock

ROOM = "sensor.alex_room"


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    hass.states.async_set(PERSON, "home")
    for e in ("hall_pir", "office_radar", "kitchen_pir", "office_phone", "living_phone"):
        hass.states.async_set(f"binary_sensor.{e}", "off")
    hass.states.async_set("binary_sensor.living_door", "off")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def _set(hass: HomeAssistant, clock: Clock, entity: str, state: str, at: float) -> None:
    clock.now = at
    hass.states.async_set(entity, state)
    await hass.async_block_till_done()


async def test_walk_and_occupancy(hass: HomeAssistant, entry: MockConfigEntry, clock: Clock) -> None:
    await _setup(hass, entry)
    assert hass.states.get(ROOM).state == "unknown"
    await _set(hass, clock, "binary_sensor.office_radar", "on", 1001)
    assert hass.states.get(ROOM).state == "office"
    assert hass.states.get("binary_sensor.alex_room_office").state == "on"
    await _set(hass, clock, "binary_sensor.hall_pir", "on", 1100)
    await _set(hass, clock, "binary_sensor.office_radar", "off", 1101)
    await _set(hass, clock, "binary_sensor.living_door", "on", 1110)
    state = hass.states.get(ROOM)
    assert state.state == "living"
    assert state.attributes["area_name"] == "Living" and state.attributes["reason"] == "path"
    assert hass.states.get("binary_sensor.alex_room_office").state == "off"
    assert hass.states.get("binary_sensor.alex_room_living").state == "on"


async def test_wall_jump_and_unavailable(hass: HomeAssistant, entry: MockConfigEntry, clock: Clock) -> None:
    await _setup(hass, entry)
    await _set(hass, clock, "binary_sensor.office_radar", "on", 1001)
    await _set(hass, clock, "binary_sensor.office_radar", "off", 1050)
    await _set(hass, clock, "binary_sensor.kitchen_pir", "on", 2000)  # no hall in between
    assert hass.states.get(ROOM).state == "office"
    assert hass.states.get(ROOM).attributes["candidate"] == "kitchen"
    await _set(hass, clock, "binary_sensor.living_door", "unavailable", 2010)
    await _set(hass, clock, "binary_sensor.living_door", "off", 2020)  # back from unavailable is no move
    assert hass.states.get(ROOM).state == "office"


async def test_existing_occupancy_sensor_keeps_its_id(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    er.async_get(hass).async_get_or_create(
        "binary_sensor", DOMAIN, f"{entry.entry_id}_occupancy_office", suggested_object_id="my_office", config_entry=entry
    )
    await _setup(hass, entry)
    assert hass.states.get("binary_sensor.my_office") is not None
    assert hass.states.get("binary_sensor.alex_room_office") is None


async def test_not_home(hass: HomeAssistant, entry: MockConfigEntry, clock: Clock) -> None:
    await _setup(hass, entry)
    await _set(hass, clock, "binary_sensor.office_radar", "on", 1001)
    await _set(hass, clock, PERSON, "not_home", 1100)
    clock.now = 1300
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=6))  # the registered 5 s tick, not a direct call
    await hass.async_block_till_done()
    assert hass.states.get(ROOM).state == "not_home"


async def test_stuck_sensor_issue(hass: HomeAssistant, entry: MockConfigEntry, clock: Clock) -> None:
    await _setup(hass, entry)
    await _set(hass, clock, "binary_sensor.office_radar", "on", 1001)
    await _set(hass, clock, "binary_sensor.hall_pir", "on", 1100)
    await _set(hass, clock, "binary_sensor.kitchen_pir", "on", 1110)  # stays on, but kitchen is not reachable
    await _set(hass, clock, "binary_sensor.living_door", "on", 1120)
    assert hass.states.get(ROOM).state == "living"
    stuck = (DOMAIN, f"stuck_{entry.entry_id}_binary_sensor.office_radar")
    clock.now = 1100 + 1800  # counted from leaving the office at 1100, not from the radar turning on
    entry.runtime_data._on_tick(None)
    await hass.async_block_till_done()
    assert hass.states.get(ROOM).attributes["stuck_sensors"] == ["binary_sensor.office_radar"]
    assert stuck not in ir.async_get(hass).issues  # skipped after 30 min, the repair issue waits for report_after
    clock.now = 1100 + 10800 - 1
    entry.runtime_data._on_tick(None)
    assert stuck not in ir.async_get(hass).issues
    clock.now = 1100 + 10800
    entry.runtime_data._on_tick(None)
    await hass.async_block_till_done()
    issues = ir.async_get(hass).issues
    assert (DOMAIN, f"stuck_{entry.entry_id}_binary_sensor.office_radar") in issues
    assert await hass.config_entries.async_unload(entry.entry_id)  # unloading while the issue is open removes it
    await hass.async_block_till_done()
    assert (DOMAIN, f"stuck_{entry.entry_id}_binary_sensor.office_radar") not in ir.async_get(hass).issues
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await _set(hass, clock, "binary_sensor.office_radar", "off", 3000)
    assert (DOMAIN, f"stuck_{entry.entry_id}_binary_sensor.office_radar") not in ir.async_get(hass).issues


async def test_stuck_sensor_issue_stays_until_the_sensor_turns_off(
    hass: HomeAssistant, entry: MockConfigEntry, clock: Clock
) -> None:
    await _setup(hass, entry)
    await _set(hass, clock, "binary_sensor.office_radar", "on", 1001)
    await _set(hass, clock, "binary_sensor.hall_pir", "on", 1100)
    await _set(hass, clock, "binary_sensor.living_door", "on", 1120)
    clock.now = 1100 + 10800
    entry.runtime_data._on_tick(None)
    issue = (DOMAIN, f"stuck_{entry.entry_id}_binary_sensor.office_radar")
    assert issue in ir.async_get(hass).issues
    await _set(hass, clock, PERSON, "not_home", 12000)  # leaving home repairs nothing
    clock.now = 12200
    entry.runtime_data._on_tick(None)
    await hass.async_block_till_done()
    assert hass.states.get(ROOM).state == "not_home" and hass.states.get(ROOM).attributes["stuck_sensors"] == []
    assert issue in ir.async_get(hass).issues
    await _set(hass, clock, "binary_sensor.office_radar", "off", 12300)
    assert issue not in ir.async_get(hass).issues


BT = "device_tracker.alex_phone"


def _bt_entry(hass: HomeAssistant) -> MockConfigEntry:
    """The flat with a Bluetooth tracker and scanners in the living room and the kitchen."""
    scanner_host = MockConfigEntry(domain="bluetooth")
    scanner_host.add_to_hass(hass)
    devices = dr.async_get(hass)
    scanners = {
        room: devices.async_get_or_create(
            config_entry_id=scanner_host.entry_id, connections={(dr.CONNECTION_BLUETOOTH, mac)}
        ).id
        for room, mac in (("living", "AA:00:00:00:00:01"), ("kitchen", "aa:00:00:00:00:02"))
    }
    tracker = BT
    rooms = {room: {**cfg, "scanners": [scanners[room]] if room in scanners else []} for room, cfg in ROOMS.items()}
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Alex",
        data={"person": PERSON, "phone_tracker": tracker},
        unique_id=PERSON,
        subentries_data=[
            ConfigSubentryData(
                data={"area": room, "motion": [], "doors": [], "phones": [], **cfg},
                subentry_type="room",
                title=room.capitalize(),
                unique_id=room,
            )
            for room, cfg in rooms.items()
        ],
    )
    entry.add_to_hass(hass)
    return entry


async def test_bluetooth_tracker_at_start_is_no_step(hass: HomeAssistant, areas: None, clock: Clock) -> None:
    """A reload while the phone sits next door: the scanner's room only shows the phone, it does not take the person."""
    entry = _bt_entry(hass)
    hass.states.async_set(BT, "home", {"source": "AA:00:00:00:00:01"})  # living, next to the kitchen
    hass.states.async_set(PERSON, "home")
    hass.states.async_set("binary_sensor.kitchen_pir", "on")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(ROOM).state == "kitchen"


async def test_bluetooth_scanner_is_a_phone_signal(hass: HomeAssistant, areas: None, clock: Clock) -> None:
    """The scanner named in the tracker's source attribute gives its room the phone signal."""
    entry, tracker = _bt_entry(hass), BT
    hass.states.async_set(tracker, "home", {"source": "AA:00:00:00:00:02"})  # kitchen, before setup
    await _setup(hass, entry)
    await _set(hass, clock, "binary_sensor.office_radar", "on", 1001)
    await _set(hass, clock, "binary_sensor.office_radar", "off", 1010)
    assert hass.states.get(ROOM).state == "office"  # kitchen phone signal alone never jumps a wall

    await _set(hass, clock, "binary_sensor.hall_pir", "on", 1100)
    clock.now = 1105
    hass.states.async_set(tracker, "home", {"source": "AA:00:00:00:00:01"})
    await hass.async_block_till_done()
    state = hass.states.get(ROOM)
    assert (state.state, state.attributes["reason"]) == ("living", "phone")

    clock.now = 1200
    hass.states.async_set(tracker, "home", {"source": "AA:00:00:00:00:02"})  # lower case in the registry
    await hass.async_block_till_done()
    assert hass.states.get(ROOM).state == "kitchen"

    clock.now = 1300
    hass.states.async_set(tracker, "not_home", {})
    await hass.async_block_till_done()
    assert hass.states.get(ROOM).state == "kitchen"  # losing the signal moves nobody


async def test_away_at_setup_is_not_home(hass: HomeAssistant, entry: MockConfigEntry, clock: Clock) -> None:
    hass.states.async_set(PERSON, "not_home")  # away before the entry starts, no room ever
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    clock.now = 1200
    entry.runtime_data._on_tick(None)
    await hass.async_block_till_done()
    assert hass.states.get(ROOM).state == "not_home"


async def test_away_at_setup_with_a_sensor_on_sets_no_room(
    hass: HomeAssistant, entry: MockConfigEntry, clock: Clock
) -> None:
    hass.states.async_set(PERSON, "not_home")
    with freeze_time(dt_util.utcnow() - timedelta(hours=5)):
        hass.states.async_set("binary_sensor.kitchen_pir", "on")  # hangs since long
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(ROOM).state == "not_home"  # at once, not after away_delay
    assert hass.states.get("binary_sensor.alex_room_kitchen").state == "off"
    await _set(hass, clock, PERSON, "home", 2200)  # home 20 min later: the old sensor is no sign of anybody
    assert hass.states.get("binary_sensor.alex_room_kitchen").state == "off"


async def test_person_turning_up_late_as_not_home(hass: HomeAssistant, entry: MockConfigEntry, clock: Clock) -> None:
    hass.states.async_set("binary_sensor.kitchen_pir", "on")
    assert await hass.config_entries.async_setup(entry.entry_id)  # the person entity is not there yet
    await hass.async_block_till_done()
    assert hass.states.get(ROOM).state == "kitchen"
    await _set(hass, clock, PERSON, "not_home", 1001)
    assert hass.states.get(ROOM).state == "not_home"
    await _set(hass, clock, PERSON, "home", 1010)
    assert hass.states.get(ROOM).state == "kitchen"
    await _set(hass, clock, PERSON, "unknown", 1030)  # later a zone flaps over unknown: away_delay holds
    await _set(hass, clock, PERSON, "not_home", 1031)
    assert hass.states.get(ROOM).state == "kitchen"


async def test_renamed_entity_is_followed_and_a_missing_one_reported(
    hass: HomeAssistant, entry: MockConfigEntry, clock: Clock
) -> None:
    registry = er.async_get(hass)
    registry.async_get_or_create("binary_sensor", "test", "hall", suggested_object_id="hall_pir")
    registry.async_get_or_create("person", "test", "alex", suggested_object_id="alex")
    registry.async_get_or_create("binary_sensor", "test", "late", suggested_object_id="late_pir")  # registered, no state yet
    hass.config_entries.async_update_subentry(
        entry, hall := next(s for s in entry.subentries.values() if s.unique_id == "hall"),
        data={**hall.data, "doors": ["binary_sensor.late_pir"]},
    )
    await _setup(hass, entry)
    missing_id = (DOMAIN, f"missing_{entry.entry_id}")
    missing = ir.async_get(hass).issues[missing_id]
    assert missing.translation_placeholders == {"entities": "media_player.living_tv"}  # no state, not registered
    hass.states.async_remove("binary_sensor.kitchen_pir")  # an entity without registry entry goes away ...
    await hass.async_block_till_done()
    assert "binary_sensor.kitchen_pir" in ir.async_get(hass).issues[missing_id].translation_placeholders["entities"]
    hass.states.async_set("binary_sensor.kitchen_pir", "off")  # ... and is back
    await hass.async_block_till_done()
    assert ir.async_get(hass).issues[missing_id].translation_placeholders == {"entities": "media_player.living_tv"}
    registry.async_remove("binary_sensor.late_pir")  # never had a state, now the registry entry goes as well
    await hass.async_block_till_done()
    assert "binary_sensor.late_pir" in ir.async_get(hass).issues[missing_id].translation_placeholders["entities"]
    registry.async_update_entity("person.alex", new_entity_id="person.alexa")
    await hass.async_block_till_done()
    assert entry.data["person"] == "person.alexa" and entry.unique_id == "person.alexa"
    hass.states.async_set("person.alexa", "home")
    registry.async_update_entity("binary_sensor.hall_pir", new_entity_id="binary_sensor.corridor_pir")
    await hass.async_block_till_done()
    hall = next(s for s in entry.subentries.values() if s.unique_id == "hall")
    assert hall.data["motion"] == ["binary_sensor.corridor_pir"]
    await _set(hass, clock, "binary_sensor.corridor_pir", "off", 1000)
    await _set(hass, clock, "binary_sensor.office_radar", "on", 1001)
    await _set(hass, clock, "binary_sensor.corridor_pir", "on", 1100)  # the reloaded tracker listens to the new id
    assert hass.states.get(ROOM).state == "hall"
    assert await hass.config_entries.async_unload(entry.entry_id)  # unloading takes the issue along
    await hass.async_block_till_done()
    assert missing_id not in ir.async_get(hass).issues


async def test_no_missing_entity_issue_while_ha_starts(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """Entities turn up one after another during startup; the check waits until Home Assistant runs."""
    hass.set_state(CoreState.not_running)
    hass.config_entries.async_update_subentry(
        entry, hall := next(s for s in entry.subentries.values() if s.unique_id == "hall"),
        data={**hall.data, "doors": ["binary_sensor.late_pir"]},
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    hass.states.async_set("binary_sensor.late_pir", "off")  # the first one is up, living_tv is just not loaded yet
    await hass.async_block_till_done()
    assert (DOMAIN, f"missing_{entry.entry_id}") not in ir.async_get(hass).issues


async def test_short_outage_of_a_pir_is_no_step(hass: HomeAssistant, entry: MockConfigEntry, clock: Clock) -> None:
    """Under five minutes of unavailable is a dropout, not a sleeping sensor: back with on only counts as on."""
    await _setup(hass, entry)
    await _set(hass, clock, "binary_sensor.office_radar", "on", 1001)
    await _set(hass, clock, "binary_sensor.office_radar", "off", 1010)
    with freeze_time(dt_util.utcnow() - timedelta(minutes=2)):
        hass.states.async_set("binary_sensor.hall_pir", "unavailable")
    clock.now = 1100
    hass.states.async_set("binary_sensor.hall_pir", "on", {"device_class": "motion"})
    await hass.async_block_till_done()
    assert hass.states.get(ROOM).state == "office"


async def test_door_closed_behind_is_no_step_back(hass: HomeAssistant, entry: MockConfigEntry, clock: Clock) -> None:
    await _setup(hass, entry)
    await _set(hass, clock, "binary_sensor.living_door", "on", 1001)
    assert hass.states.get(ROOM).state == "living"
    await _set(hass, clock, "binary_sensor.hall_pir", "on", 1020)
    await _set(hass, clock, "binary_sensor.living_door", "off", 1025)  # pulled shut from the hall
    assert hass.states.get(ROOM).state == "hall"
    await _set(hass, clock, "binary_sensor.living_door", "on", 1030)  # opened again: back in
    assert hass.states.get(ROOM).state == "living"


async def test_door_back_from_unavailable_open_is_no_move(
    hass: HomeAssistant, entry: MockConfigEntry, clock: Clock
) -> None:
    await _setup(hass, entry)
    await _set(hass, clock, "binary_sensor.hall_pir", "on", 1001)
    await _set(hass, clock, "binary_sensor.hall_pir", "off", 1010)
    await _set(hass, clock, "binary_sensor.living_door", "unavailable", 1020)
    await _set(hass, clock, "binary_sensor.living_door", "on", 1030)  # reconnects while open: nobody walked through
    assert hass.states.get(ROOM).state == "hall"
    assert not entry.runtime_data.engine.is_on("binary_sensor.living_door")  # and an open door keeps no room busy


async def test_back_from_unavailable_is_no_step(hass: HomeAssistant, entry: MockConfigEntry, clock: Clock) -> None:
    await _setup(hass, entry)
    await _set(hass, clock, "binary_sensor.hall_pir", "on", 1001)
    await _set(hass, clock, "binary_sensor.hall_pir", "off", 1010)
    await _set(hass, clock, "binary_sensor.office_radar", "unavailable", 1020)
    await _set(hass, clock, "binary_sensor.office_radar", "on", 1030)  # reconnects with on
    assert hass.states.get(ROOM).state == "hall"
    await _set(hass, clock, "binary_sensor.office_radar", "off", 1040)
    await _set(hass, clock, "binary_sensor.office_radar", "on", 1050)  # a real edge counts again
    assert hass.states.get(ROOM).state == "office"


async def test_sensor_turning_up_on_after_setup(hass: HomeAssistant, entry: MockConfigEntry, clock: Clock) -> None:
    """After a restart the integrations load later: the first on (from unavailable) still sets the first room."""
    await _setup(hass, entry)
    await _set(hass, clock, "binary_sensor.office_radar", "unavailable", 1001)
    await _set(hass, clock, "binary_sensor.office_radar", "on", 1002)
    assert hass.states.get(ROOM).state == "office"


async def test_stuck_at_start_does_not_take_the_room(hass: HomeAssistant, entry: MockConfigEntry, clock: Clock) -> None:
    hass.states.async_set(PERSON, "home")
    for e in ("hall_pir", "office_phone", "living_phone"):
        hass.states.async_set(f"binary_sensor.{e}", "off")
    hass.states.async_set("binary_sensor.living_door", "off")
    old = dt_util.utcnow() - timedelta(hours=2)
    with freeze_time(old):
        hass.states.async_set("binary_sensor.office_radar", "on")  # on for 2 h: stuck
    hass.states.async_set("binary_sensor.kitchen_pir", "on")  # fresh
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(ROOM).state == "kitchen"


async def _seed(hass: HomeAssistant, entry: MockConfigEntry, ages: dict[str, timedelta]) -> None:
    """Set up with these sensors on since 'age' ago, everything else off."""
    hass.states.async_set(PERSON, "home")
    for e in ("hall_pir", "office_radar", "kitchen_pir", "office_phone", "living_phone", "living_door"):
        hass.states.async_set(f"binary_sensor.{e}", "off")
    for e, age in sorted(ages.items(), key=lambda kv: -kv[1]):
        with freeze_time(dt_util.utcnow() - age):
            hass.states.async_set(f"binary_sensor.{e}", "on")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_newest_sensor_at_start_wins(hass: HomeAssistant, entry: MockConfigEntry, clock: Clock) -> None:
    await _seed(hass, entry, {"office_radar": timedelta(minutes=10), "hall_pir": timedelta(seconds=5)})
    assert hass.states.get(ROOM).state == "hall"


async def test_long_on_radar_alone_at_start_is_presence(
    hass: HomeAssistant, entry: MockConfigEntry, clock: Clock
) -> None:
    await _seed(hass, entry, {"office_radar": timedelta(hours=1)})  # reload while sitting at the desk
    assert hass.states.get(ROOM).state == "office"


async def test_phone_newer_than_radar_at_start(hass: HomeAssistant, entry: MockConfigEntry, clock: Clock) -> None:
    await _seed(hass, entry, {"office_radar": timedelta(minutes=5), "office_phone": timedelta(seconds=10)})
    assert hass.states.get(ROOM).state == "office"


async def test_phone_node_events(hass: HomeAssistant, entry: MockConfigEntry, clock: Clock) -> None:
    """A phone node switching on moves into a reachable room only; through a wall it stays a signal."""
    await _setup(hass, entry)
    await _set(hass, clock, "binary_sensor.hall_pir", "on", 1001)
    await _set(hass, clock, "binary_sensor.living_phone", "on", 1010)
    state = hass.states.get(ROOM)
    assert (state.state, state.attributes["reason"]) == ("living", "phone")
    await _set(hass, clock, "binary_sensor.hall_pir", "off", 1020)
    await _set(hass, clock, "binary_sensor.office_radar", "on", 1500)  # office is not next to living: candidate
    await _set(hass, clock, "binary_sensor.office_phone", "on", 1510)  # living still has the phone: no confirmation
    state = hass.states.get(ROOM)
    assert (state.state, state.attributes["candidate"]) == ("living", "office")


async def test_sleeping_sensor_wakes_with_motion(hass: HomeAssistant, entry: MockConfigEntry, clock: Clock) -> None:
    """A battery PIR that was unavailable for a while and comes back with on is real motion."""
    await _setup(hass, entry)
    await _set(hass, clock, "binary_sensor.office_radar", "on", 1001)
    await _set(hass, clock, "binary_sensor.office_radar", "off", 1010)
    with freeze_time(dt_util.utcnow() - timedelta(minutes=10)):
        hass.states.async_set("binary_sensor.hall_pir", "unavailable")
    clock.now = 1600
    hass.states.async_set("binary_sensor.hall_pir", "on", {"device_class": "motion"})
    await hass.async_block_till_done()
    state = hass.states.get(ROOM)
    assert (state.state, state.attributes["reason"]) == ("hall", "path")


async def test_radar_back_after_long_outage_is_no_step(
    hass: HomeAssistant, entry: MockConfigEntry, clock: Clock
) -> None:
    """A radar (occupancy) does not sleep: back with on after a long outage only counts as on."""
    await _setup(hass, entry)
    await _set(hass, clock, "binary_sensor.hall_pir", "on", 1001)
    with freeze_time(dt_util.utcnow() - timedelta(minutes=10)):
        hass.states.async_set("binary_sensor.office_radar", "unavailable")
    clock.now = 1600
    hass.states.async_set("binary_sensor.office_radar", "on", {"device_class": "occupancy"})
    await hass.async_block_till_done()
    assert hass.states.get(ROOM).state == "hall"


async def test_media_player_holds_the_room(hass: HomeAssistant, entry: MockConfigEntry, clock: Clock) -> None:
    hass.states.async_set("media_player.living_tv", "paused")  # already paused at start
    await _setup(hass, entry)
    await _set(hass, clock, "binary_sensor.living_door", "on", 1001)
    assert hass.states.get(ROOM).state == "living"
    await _set(hass, clock, "media_player.living_tv", "buffering", 1050)  # a slow stream still plays
    await _set(hass, clock, "binary_sensor.kitchen_pir", "on", 1100)
    await _set(hass, clock, "binary_sensor.kitchen_pir", "off", 1110)
    assert hass.states.get(ROOM).state == "living"
    assert hass.states.get(ROOM).attributes["candidate"] == "kitchen"
    await _set(hass, clock, "media_player.living_tv", "unavailable", 1120)  # gone counts as stopped
    await _set(hass, clock, "binary_sensor.kitchen_pir", "on", 1130)
    assert hass.states.get(ROOM).state == "kitchen"


async def test_resuming_a_player_sets_the_room(hass: HomeAssistant, entry: MockConfigEntry, clock: Clock) -> None:
    await _setup(hass, entry)
    await _set(hass, clock, "binary_sensor.office_radar", "on", 1001)
    await _set(hass, clock, "binary_sensor.living_phone", "on", 1100)  # no path: only the phone signal
    await _set(hass, clock, "media_player.living_tv", "playing", 1110)
    await _set(hass, clock, "media_player.living_tv", "idle", 1120)
    await _set(hass, clock, "media_player.living_tv", "playing", 1130)  # the next episode starts by itself
    await _set(hass, clock, "media_player.living_tv", "paused", 1140)
    assert hass.states.get(ROOM).state == "office"
    await _set(hass, clock, "media_player.living_tv", "playing", 1150)
    state = hass.states.get(ROOM)
    assert state.state == "living" and state.attributes["reason"] == "action"


async def test_resuming_through_buffering_sets_the_room(
    hass: HomeAssistant, entry: MockConfigEntry, clock: Clock
) -> None:
    await _setup(hass, entry)
    await _set(hass, clock, "binary_sensor.office_radar", "on", 1001)
    await _set(hass, clock, "media_player.living_tv", "paused", 1100)
    await _set(hass, clock, "media_player.living_tv", "buffering", 1110)  # the phone is not near: nobody there
    assert hass.states.get(ROOM).state == "office"
    await _set(hass, clock, "binary_sensor.living_phone", "on", 1120)
    await _set(hass, clock, "media_player.living_tv", "playing", 1130)
    assert hass.states.get(ROOM).state == "office"  # out of buffering is no hand
    await _set(hass, clock, "media_player.living_tv", "paused", 1140)
    await _set(hass, clock, "media_player.living_tv", "buffering", 1150)
    assert hass.states.get(ROOM).state == "living"


async def test_action_sensor_sets_the_room(hass: HomeAssistant, entry: MockConfigEntry, clock: Clock) -> None:
    sub = next(s for s in entry.subentries.values() if s.unique_id == "office")
    hass.config_entries.async_update_subentry(entry, sub, data={**sub.data, "actions": ["sensor.office_pc"]})
    hass.states.async_set("sensor.office_pc", "ON")  # on at the start: no news
    await _setup(hass, entry)
    await _set(hass, clock, "binary_sensor.kitchen_pir", "on", 1001)  # stays on, the kitchen is busy
    await _set(hass, clock, "binary_sensor.office_radar", "on", 1100)
    assert hass.states.get(ROOM).state == "kitchen"
    await _set(hass, clock, "sensor.office_pc", "unavailable", 1110)
    await _set(hass, clock, "sensor.office_pc", "ON", 1120)  # back, nobody touched it
    await _set(hass, clock, "sensor.office_pc", "OFF", 1130)
    assert hass.states.get(ROOM).state == "kitchen"
    await _set(hass, clock, "sensor.office_pc", "ON", 1140)
    state = hass.states.get(ROOM)
    assert state.state == "office" and state.attributes["reason"] == "action"
    await _set(hass, clock, "sensor.office_pc", "OFF", 1150)  # not used any more says nothing about leaving
    assert hass.states.get(ROOM).state == "office"


async def test_action_sensor_on_at_start_sets_no_first_room(
    hass: HomeAssistant, entry: MockConfigEntry, clock: Clock
) -> None:
    sub = next(s for s in entry.subentries.values() if s.unique_id == "office")
    hass.config_entries.async_update_subentry(entry, sub, data={**sub.data, "actions": ["binary_sensor.office_pc"]})
    hass.states.async_set("binary_sensor.office_pc", "on")
    await _setup(hass, entry)
    assert hass.states.get(ROOM).state == "unknown"
    await _set(hass, clock, "binary_sensor.kitchen_pir", "on", 1001)
    await _set(hass, clock, "binary_sensor.office_pc", "off", 1010)
    await _set(hass, clock, "binary_sensor.office_pc", "on", 1020)  # it is no motion sensor and cannot back itself
    assert hass.states.get(ROOM).state == "kitchen"


SINCE = "2026-01-02T03:04:05+00:00"


SENSORS = ("hall_pir", "office_radar", "kitchen_pir", "office_phone", "living_phone", "living_door")


async def _boot(hass: HomeAssistant, entry: MockConfigEntry, room: str, on_before: tuple[str, ...] = (),
                person: str | None = "home") -> None:
    """The first half of a cold start with a stored room: the entry is set up, no sensor is there yet."""
    er.async_get(hass).async_get_or_create(
        "sensor", DOMAIN, f"{entry.entry_id}_room", suggested_object_id="alex_room", config_entry=entry
    )
    on = [f"binary_sensor.{e}" for e in on_before]
    mock_restore_cache_with_extra_data(hass, [(State(ROOM, room, {"since": SINCE}), {"on": on})])
    hass.set_state(CoreState.not_running)
    if person:
        hass.states.async_set(PERSON, person)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def _started(hass: HomeAssistant, **back: str) -> None:
    """The second half: the sensors turn up, then Home Assistant runs."""
    for e in SENSORS:
        if hass.states.get(f"binary_sensor.{e}") is None:
            hass.states.async_set(f"binary_sensor.{e}", "unavailable")
            hass.states.async_set(f"binary_sensor.{e}", back.get(e, "off"))
    hass.states.async_set("media_player.living_tv", back.get("living_tv", "off"))
    await hass.async_block_till_done()
    hass.set_state(CoreState.running)
    hass.bus.async_fire("homeassistant_started")
    await hass.async_block_till_done()


async def _restart(
    hass: HomeAssistant, entry: MockConfigEntry, room: str, on_before: tuple[str, ...] = (), person: str = "home",
    **back: str,
) -> None:
    await _boot(hass, entry, room, on_before, person)
    await _started(hass, **back)


async def test_room_survives_a_restart(hass: HomeAssistant, entry: MockConfigEntry, clock: Clock) -> None:
    """A room without a motion sensor of its own: nothing would ever set it while the person sits still."""
    seen: list[str] = []
    hass.bus.async_listen(
        "state_changed",
        lambda e: seen.append(e.data["new_state"].state)
        if e.data["entity_id"] == "binary_sensor.alex_room_living" and e.data["new_state"] else None,
    )
    await _restart(hass, entry, "living")
    state = hass.states.get(ROOM)
    assert (state.state, state.attributes["reason"], state.attributes["since"]) == ("living", "restored", SINCE)
    assert set(seen) == {"on"}  # never off in between, that would look like somebody entering
    await _set(hass, clock, "binary_sensor.hall_pir", "on", 1010)
    await _set(hass, clock, "binary_sensor.office_radar", "on", 1015)
    assert hass.states.get(ROOM).state == "office"


async def test_restart_with_a_sensor_on_elsewhere(hass: HomeAssistant, entry: MockConfigEntry, clock: Clock) -> None:
    """The phone or the TV speaks for the restored room, so a radar turning on far away moves nobody."""
    await _restart(hass, entry, "living", office_radar="on", living_phone="on")
    assert hass.states.get(ROOM).state == "living"


async def test_restart_tv_holds_the_room(hass: HomeAssistant, entry: MockConfigEntry, clock: Clock) -> None:
    await _restart(hass, entry, "living", kitchen_pir="on", living_tv="paused")
    assert hass.states.get(ROOM).state == "living"


async def test_walked_during_the_restart(hass: HomeAssistant, entry: MockConfigEntry, clock: Clock) -> None:
    """Nothing speaks for the restored room and the radar is newly on: the person walked meanwhile."""
    await _restart(hass, entry, "living", office_radar="on")
    assert hass.states.get(ROOM).state == "office"


async def test_sensor_on_since_before_the_restart_is_no_news(
    hass: HomeAssistant, entry: MockConfigEntry, clock: Clock
) -> None:
    await _restart(hass, entry, "living", ("office_radar",), office_radar="on")
    assert hass.states.get(ROOM).state == "living"
    await _set(hass, clock, "binary_sensor.office_radar", "unavailable", 1005)
    await _set(hass, clock, "binary_sensor.office_radar", "on", 1006)
    assert hass.states.get(ROOM).state == "living"


async def test_first_edge_after_a_restart_needs_no_path(
    hass: HomeAssistant, entry: MockConfigEntry, clock: Clock
) -> None:
    await _restart(hass, entry, "living")
    await _set(hass, clock, "binary_sensor.office_radar", "on", 1170)
    assert hass.states.get(ROOM).state == "office"


async def test_late_edge_after_a_restart_is_only_a_candidate(
    hass: HomeAssistant, entry: MockConfigEntry, clock: Clock
) -> None:
    await _restart(hass, entry, "living")
    await _set(hass, clock, "binary_sensor.office_radar", "on", 1190)
    assert hass.states.get(ROOM).state == "living"
    assert hass.states.get(ROOM).attributes["candidate"] == "office"


async def test_sensor_late_after_a_restart(hass: HomeAssistant, entry: MockConfigEntry, clock: Clock) -> None:
    """An integration that loads after the start brings the news later."""
    await _restart(hass, entry, "living", office_radar="unavailable")
    await _set(hass, clock, "binary_sensor.office_radar", "on", 1030)
    assert hass.states.get(ROOM).state == "office"


async def test_restart_does_not_wait_for_an_action_sensor(
    hass: HomeAssistant, entry: MockConfigEntry, clock: Clock
) -> None:
    """A computer that is switched off stays unavailable, it must not delay the decision about the room."""
    sub = next(s for s in entry.subentries.values() if s.unique_id == "office")
    hass.config_entries.async_update_subentry(entry, sub, data={**sub.data, "actions": ["sensor.office_pc"]})
    hass.states.async_set("sensor.office_pc", "unavailable")
    await _restart(hass, entry, "office", kitchen_pir="on")
    assert hass.states.get(ROOM).state == "kitchen"


async def test_away_after_a_restart(
    hass: HomeAssistant, entry: MockConfigEntry, clock: Clock
) -> None:
    await _restart(hass, entry, "living", person="not_home", living_phone="on")
    assert hass.states.get(ROOM).state == "not_home"
    assert hass.states.get("binary_sensor.alex_room_living").state == "off"


async def test_home_during_the_restart(hass: HomeAssistant, entry: MockConfigEntry, clock: Clock) -> None:
    await _restart(hass, entry, "not_home")
    assert hass.states.get(ROOM).state == "not_home"  # as after every arrival, until the first sign
    await _set(hass, clock, "binary_sensor.kitchen_pir", "on", 1010)
    assert hass.states.get(ROOM).state == "kitchen"


async def test_removed_room_is_not_restored(hass: HomeAssistant, entry: MockConfigEntry, clock: Clock) -> None:
    await _restart(hass, entry, "attic")
    assert hass.states.get(ROOM).state == "unknown"


async def test_shutdown_keeps_the_room_to_restore(hass: HomeAssistant, entry: MockConfigEntry, clock: Clock) -> None:
    await _setup(hass, entry)
    await _set(hass, clock, "binary_sensor.kitchen_pir", "on", 1001)
    hass.set_state(CoreState.stopping)
    for e in ("kitchen_pir", "living_phone"):
        await _set(hass, clock, f"binary_sensor.{e}", "unavailable", 1100)
    await _set(hass, clock, "binary_sensor.living_door", "on", 1101)
    entry.runtime_data._on_tick(None)
    stored = next(s for s in restore_data(hass).async_get_stored_states() if s.state.entity_id == ROOM)
    assert stored.state.state == "kitchen"
    assert stored.extra_data.as_dict() == {"on": ["binary_sensor.kitchen_pir"]}


async def test_room_survives_a_reload(hass: HomeAssistant, entry: MockConfigEntry, clock: Clock) -> None:
    await _setup(hass, entry)
    await _set(hass, clock, "binary_sensor.hall_pir", "on", 1001)
    await _set(hass, clock, "binary_sensor.living_door", "on", 1002)
    assert hass.states.get(ROOM).state == "living"
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    clock.now = 1070
    entry.runtime_data._on_tick(None)  # settled, also without the TV
    await hass.async_block_till_done()
    assert hass.states.get(ROOM).state == "living"  # the hall sensor is still on, but was so before


async def test_edge_during_startup_waits_for_the_room(hass: HomeAssistant, entry: MockConfigEntry, clock: Clock) -> None:
    """A stray radar while Home Assistant starts; the TV and the phone of the restored room load after it."""
    await _boot(hass, entry, "living")
    await _set(hass, clock, "binary_sensor.office_radar", "off", 1005)
    await _set(hass, clock, "binary_sensor.office_radar", "on", 1010)
    assert hass.states.get(ROOM).state == "living"
    await _started(hass, living_phone="on", living_tv="playing")
    assert hass.states.get(ROOM).state == "living"


async def test_edge_during_startup_counts_if_nothing_speaks_for_the_room(
    hass: HomeAssistant, entry: MockConfigEntry, clock: Clock
) -> None:
    await _boot(hass, entry, "living")
    await _set(hass, clock, "binary_sensor.kitchen_pir", "off", 1005)
    await _set(hass, clock, "binary_sensor.kitchen_pir", "on", 1010)
    await _set(hass, clock, "binary_sensor.kitchen_pir", "off", 1020)
    await _started(hass)
    assert hass.states.get(ROOM).state == "kitchen"


async def test_long_startup_does_not_follow_the_phone(hass: HomeAssistant, entry: MockConfigEntry, clock: Clock) -> None:
    """phone_return must not run while the restored room's own signals are missing."""
    await _boot(hass, entry, "kitchen")
    await _set(hass, clock, "binary_sensor.living_phone", "off", 1004)
    await _set(hass, clock, "binary_sensor.living_phone", "on", 1005)
    clock.now = 1200
    entry.runtime_data._on_tick(None)
    await hass.async_block_till_done()
    assert hass.states.get(ROOM).state == "kitchen"
    await _started(hass)
    clock.now = 1259
    entry.runtime_data._on_tick(None)
    await hass.async_block_till_done()
    assert hass.states.get(ROOM).state == "kitchen"  # 60 s for a sign of its own, as always
    clock.now = 1261
    entry.runtime_data._on_tick(None)
    await hass.async_block_till_done()
    assert hass.states.get(ROOM).state == "living"


async def test_room_waits_for_its_devices_to_connect(hass: HomeAssistant, entry: MockConfigEntry, clock: Clock) -> None:
    await _restart(hass, entry, "living", office_radar="on", living_phone="unavailable")
    assert hass.states.get(ROOM).state == "living"
    await _set(hass, clock, "binary_sensor.living_phone", "on", 1005)
    clock.now = 1100
    entry.runtime_data._on_tick(None)
    await hass.async_block_till_done()
    assert hass.states.get(ROOM).state == "living"


async def test_room_waits_a_minute_at_most(hass: HomeAssistant, entry: MockConfigEntry, clock: Clock) -> None:
    await _restart(hass, entry, "living", office_radar="on", living_phone="unavailable")
    clock.now = 1059
    entry.runtime_data._on_tick(None)
    assert entry.runtime_data.snapshot.room == "living"
    clock.now = 1060
    entry.runtime_data._on_tick(None)
    assert entry.runtime_data.snapshot.room == "office"


async def test_motion_in_the_restored_room_proves_it(hass: HomeAssistant, entry: MockConfigEntry, clock: Clock) -> None:
    await _restart(hass, entry, "kitchen")
    await _set(hass, clock, "binary_sensor.kitchen_pir", "on", 1010)
    await _set(hass, clock, "binary_sensor.kitchen_pir", "off", 1040)
    await _set(hass, clock, "binary_sensor.office_radar", "on", 1050)
    assert hass.states.get(ROOM).state == "kitchen"
    assert hass.states.get(ROOM).attributes["candidate"] == "office"


async def test_was_away_and_the_person_loads_late(hass: HomeAssistant, entry: MockConfigEntry, clock: Clock) -> None:
    seen: list[str] = []
    hass.bus.async_listen(
        "state_changed", lambda e: seen.append(e.data["new_state"].state) if e.data["entity_id"] == ROOM else None
    )
    await _boot(hass, entry, "not_home", person=None)
    await _started(hass, kitchen_pir="on")
    await _set(hass, clock, PERSON, "not_home", 1005)
    assert set(seen) == {"not_home"}


async def test_bluetooth_tracker_turning_up_late_is_no_step(
    hass: HomeAssistant, areas: None, clock: Clock
) -> None:
    entry = _bt_entry(hass)
    await _boot(hass, entry, "kitchen")
    await _started(hass)
    clock.now = 1070
    entry.runtime_data._on_tick(None)  # settled without the tracker
    hass.states.async_set(BT, "home", {"source": "AA:00:00:00:00:01"})  # living, next door
    await hass.async_block_till_done()
    assert hass.states.get(ROOM).state == "kitchen"


async def test_second_restart_keeps_the_sensors_not_back_yet(
    hass: HomeAssistant, entry: MockConfigEntry, clock: Clock
) -> None:
    await _restart(hass, entry, "living", ("office_radar", "hall_pir"), office_radar="unavailable")
    assert entry.runtime_data.on_to_store() == ["binary_sensor.office_radar"]  # the hall sensor came back as off


async def test_renamed_sensor_that_is_on_is_no_news(hass: HomeAssistant, entry: MockConfigEntry, clock: Clock) -> None:
    reg = er.async_get(hass)
    reg.async_get_or_create("binary_sensor", "test", "radar", suggested_object_id="office_radar")
    await _setup(hass, entry)
    await _set(hass, clock, "binary_sensor.living_door", "on", 1001)
    await _set(hass, clock, "binary_sensor.office_radar", "on", 1002)
    assert hass.states.get(ROOM).attributes["candidate"] == "office"
    reg.async_update_entity("binary_sensor.office_radar", new_entity_id="binary_sensor.desk_radar")
    hass.states.async_remove("binary_sensor.office_radar")
    await hass.async_block_till_done()
    hass.states.async_set("binary_sensor.desk_radar", "on")
    await hass.async_block_till_done()
    clock.now = 1070
    entry.runtime_data._on_tick(None)  # settled, also without the TV
    await hass.async_block_till_done()
    assert hass.states.get(ROOM).state == "living"


async def test_home_during_the_restart_with_a_hanging_sensor(
    hass: HomeAssistant, entry: MockConfigEntry, clock: Clock
) -> None:
    await _boot(hass, entry, "not_home", ("kitchen_pir",), person=None)
    await _started(hass, kitchen_pir="on")
    await _set(hass, clock, PERSON, "home", 1005)
    assert hass.states.get(ROOM).state == "not_home"


async def test_phone_node_back_after_a_restart_is_no_step(
    hass: HomeAssistant, entry: MockConfigEntry, clock: Clock
) -> None:
    await _restart(hass, entry, "kitchen", living_phone="unavailable")
    await _set(hass, clock, "binary_sensor.living_phone", "on", 1010)
    assert hass.states.get(ROOM).state == "kitchen"


async def test_walk_during_startup_past_a_radar_still_on(
    hass: HomeAssistant, entry: MockConfigEntry, clock: Clock
) -> None:
    """The desk radar fades slowly and speaks for the office, but the steps lead away from it."""
    await _boot(hass, entry, "office", ("office_radar",))
    for e, at in (("office_radar", 1001), ("hall_pir", 1002), ("living_door", 1003)):
        await _set(hass, clock, f"binary_sensor.{e}", "on" if e == "office_radar" else "off", at)
    await _set(hass, clock, "binary_sensor.hall_pir", "on", 1029)
    await _set(hass, clock, "binary_sensor.living_door", "on", 1034)
    clock.now = 1040
    await _started(hass)
    assert hass.states.get(ROOM).state == "living"


async def test_walk_during_startup_past_a_paused_tv(hass: HomeAssistant, entry: MockConfigEntry, clock: Clock) -> None:
    await _boot(hass, entry, "living")
    for e in ("hall_pir", "office_radar"):
        await _set(hass, clock, f"binary_sensor.{e}", "off", 1001)
    await _set(hass, clock, "binary_sensor.hall_pir", "on", 1010)
    await _set(hass, clock, "binary_sensor.hall_pir", "off", 1012)
    await _set(hass, clock, "binary_sensor.office_radar", "on", 1015)
    clock.now = 1040
    await _started(hass, living_tv="paused")
    assert hass.states.get(ROOM).state == "office"


async def test_door_shut_behind_during_startup(hass: HomeAssistant, entry: MockConfigEntry, clock: Clock) -> None:
    await _boot(hass, entry, "living")
    for e in ("hall_pir", "living_door"):
        await _set(hass, clock, f"binary_sensor.{e}", "off", 1001)
    for e, state, at in (("living_door", "on", 1010), ("hall_pir", "on", 1012), ("living_door", "off", 1014)):
        await _set(hass, clock, f"binary_sensor.{e}", state, at)
    clock.now = 1040
    await _started(hass)
    assert hass.states.get(ROOM).state == "hall"


async def test_home_during_startup_after_the_sensor(hass: HomeAssistant, entry: MockConfigEntry, clock: Clock) -> None:
    """The radar turned on while the person entity still said not_home."""
    await _boot(hass, entry, "not_home", person="not_home")
    await _set(hass, clock, "binary_sensor.office_radar", "on", 1005)
    await _set(hass, clock, PERSON, "home", 1010)
    await _started(hass)
    assert hass.states.get(ROOM).state == "office"


async def test_bluetooth_tracker_hears_the_phone_late(hass: HomeAssistant, areas: None, clock: Clock) -> None:
    """The tracker is there as not_home until a scanner connects."""
    entry = _bt_entry(hass)
    hass.states.async_set(BT, "not_home")
    await _boot(hass, entry, "kitchen")
    await _started(hass)
    clock.now = 1020
    hass.states.async_set(BT, "home", {"source": "AA:00:00:00:00:01"})
    await hass.async_block_till_done()
    assert hass.states.get(ROOM).state == "kitchen"
    clock.now = 1025
    hass.states.async_set(BT, "home", {"source": "AA:00:00:00:00:02"})
    await hass.async_block_till_done()
    clock.now = 1030
    hass.states.async_set(BT, "home", {"source": "AA:00:00:00:00:01"})
    await hass.async_block_till_done()
    assert hass.states.get(ROOM).state == "living"  # from then on a change of scanner is a step again


async def test_door_shut_behind_with_the_phone_still_heard(
    hass: HomeAssistant, entry: MockConfigEntry, clock: Clock
) -> None:
    await _boot(hass, entry, "living")
    for e in ("hall_pir", "living_door"):
        await _set(hass, clock, f"binary_sensor.{e}", "off", 1001)
    for e, state, at in (("living_door", "on", 1010), ("hall_pir", "on", 1012), ("living_door", "off", 1014)):
        await _set(hass, clock, f"binary_sensor.{e}", state, at)
    clock.now = 1040
    await _started(hass, living_phone="on")
    assert hass.states.get(ROOM).state == "hall"


async def test_sensor_next_door_back_on_is_no_step(hass: HomeAssistant, entry: MockConfigEntry, clock: Clock) -> None:
    await _restart(hass, entry, "living", hall_pir="on", living_phone="on")
    assert hass.states.get(ROOM).state == "living"


async def test_radar_echo_during_startup(hass: HomeAssistant, entry: MockConfigEntry, clock: Clock) -> None:
    """The desk radar fires once more behind the person and is off again when Home Assistant runs."""
    await _boot(hass, entry, "office")
    for e in ("office_radar", "hall_pir", "living_door"):
        await _set(hass, clock, f"binary_sensor.{e}", "off", 1001)
    for e, state, at in (("hall_pir", "on", 1010), ("hall_pir", "off", 1012), ("living_door", "on", 1015),
                         ("office_radar", "on", 1030), ("office_radar", "off", 1034)):
        await _set(hass, clock, f"binary_sensor.{e}", state, at)
    clock.now = 1040
    await _started(hass)
    assert hass.states.get(ROOM).state == "living"


async def test_notes_do_not_see_later_steps(hass: HomeAssistant, entry: MockConfigEntry, clock: Clock) -> None:
    """The hall turned on after the kitchen, so it was no way into the kitchen."""
    await _boot(hass, entry, "office", ("office_radar",))
    for e, state in (("office_radar", "on"), ("hall_pir", "off"), ("living_door", "off"), ("kitchen_pir", "off")):
        await _set(hass, clock, f"binary_sensor.{e}", state, 1001)
    for e, at in (("living_door", 1010), ("kitchen_pir", 1015), ("hall_pir", 1020)):
        await _set(hass, clock, f"binary_sensor.{e}", "on", at)
    clock.now = 1040
    await _started(hass)
    assert hass.states.get(ROOM).state == "hall"
