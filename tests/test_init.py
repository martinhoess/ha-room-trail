"""The tracker follows states, entities show the room."""

from __future__ import annotations

from datetime import timedelta

from freezegun import freeze_time
from homeassistant.core import CoreState, HomeAssistant
from homeassistant.util import dt as dt_util
from homeassistant.config_entries import ConfigSubentryData
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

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
