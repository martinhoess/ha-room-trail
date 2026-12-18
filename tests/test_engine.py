"""Scenarios of openspec room-tracking, one test each."""

from custom_components.room_trail.engine import (
    REASON_AWAY,
    REASON_CANDIDATE,
    REASON_FIRST,
    REASON_PATH,
    REASON_PHONE_RETURN,
    RoomEngine,
)

HOUSE = {
    "hall": {"office", "living", "bath", "bedroom", "toilet"},
    "living": {"kitchen"},
    "kitchen": {"bath"},
}


def engine_in(room: str, now: float = 0.0) -> RoomEngine:
    eng = RoomEngine(HOUSE)
    eng.activity(room, now)
    assert eng.room == room and eng.reason == REASON_FIRST
    return eng


def test_walk_via_hall():
    eng = engine_in("office")
    eng.motion("hall", "pir", True, 100)
    assert eng.room == "hall" and eng.reason == REASON_PATH
    eng.motion("hall", "pir", False, 110)
    eng.activity("living", 120)  # door
    assert eng.room == "living" and eng.reason == REASON_PATH


def test_chain_of_neighbours():
    eng = engine_in("bath")
    eng.motion("kitchen", "pir", True, 100)
    eng.motion("kitchen", "pir", False, 105)
    eng.activity("bath", 106, "pir")  # bath is busy again ...
    eng.motion("hall", "pir", True, 110)  # ... then the hall ...
    eng.motion("hall", "pir", False, 112)
    eng.activity("office", 113, "radar")
    assert eng.room == "office"


def test_way_in_is_not_way_out():
    eng = engine_in("office")
    eng.motion("hall", "pir", True, 100)
    eng.motion("bedroom", "pir", True, 110)
    eng.motion("hall", "pir", False, 115)
    eng.motion("office", "radar", True, 130)  # radar fires once more behind us
    assert eng.room == "bedroom"


def test_wall_jump_rejected():
    eng = engine_in("bedroom")
    eng.motion("office", "radar", True, 1000)
    assert eng.room == "bedroom"
    assert eng.candidate is not None and eng.candidate.room == "office"


def test_old_trail_does_not_count():
    eng = engine_in("bedroom")
    eng.motion("hall", "pir", True, 10)
    eng.motion("hall", "pir", False, 20)
    eng.activity("bedroom", 30)
    eng.activity("office", 30 + 121)  # hall quiet for 131 s
    assert eng.room == "bedroom"


def test_missed_transit_confirmed():
    eng = engine_in("office")
    eng.motion("kitchen", "pir", True, 500)
    assert eng.room == "office"
    eng.activity("living", 530, "door")  # walked on into a neighbour of the candidate
    assert eng.room == "living" and eng.reason == REASON_CANDIDATE


def test_same_sensor_twice_is_no_proof():
    eng = engine_in("living")
    eng.motion("office", "radar", True, 500)
    eng.motion("office", "radar", False, 510)
    eng.motion("office", "radar", True, 530)
    assert eng.room == "living"


def test_phone_in_current_room_blocks_candidate():
    eng = engine_in("living")
    eng.phone("living", "node", True, 1)
    eng.motion("office", "radar", True, 500)
    eng.motion("office", "pc", True, 510)
    assert eng.room == "living"


def test_phantom_dropped():
    eng = engine_in("bedroom")
    eng.motion("office", "radar", True, 1000)
    eng.motion("office", "radar", False, 1040)
    eng.tick(1000 + 181)
    assert eng.candidate is None
    eng.motion("office", "radar", True, 1300)  # next phantom starts a fresh candidate
    assert eng.room == "bedroom"


def test_busy_room_blocks_candidate():
    eng = engine_in("toilet")
    eng.motion("toilet", "pir", True, 10)
    eng.motion("kitchen", "pir", True, 20)
    eng.motion("kitchen", "pir", False, 25)
    eng.motion("kitchen", "pir2", True, 40)
    assert eng.room == "toilet"


def test_current_activity_cancels_candidate():
    eng = engine_in("office")
    eng.motion("kitchen", "pir", True, 10)
    eng.motion("kitchen", "pir", False, 15)
    eng.activity("office", 20)
    eng.motion("kitchen", "pir", True, 30)
    assert eng.room == "office"


def test_phone_return():
    eng = engine_in("living")
    eng.phone("living", "node", True, 5)
    eng.motion("hall", "pir", True, 100)
    eng.motion("hall", "pir", False, 103)
    assert eng.room == "hall"
    eng.tick(150)
    assert eng.room == "hall"
    eng.tick(164)
    assert eng.room == "living" and eng.reason == REASON_PHONE_RETURN


def test_phone_enters_reachable_room():
    eng = engine_in("office")
    eng.motion("hall", "pir", True, 100)
    eng.motion("hall", "pir", False, 104)
    eng.phone("living", "node", True, 130)
    assert eng.room == "living"


def test_phone_alone_never_jumps():
    eng = engine_in("bedroom")
    eng.phone("living", "node", True, 1000)
    assert eng.room == "bedroom" and eng.candidate is None


def test_away_and_back():
    eng = engine_in("office")
    eng.home(False, 100)
    eng.tick(219)
    assert eng.room == "office"
    eng.tick(220)
    assert eng.room is None and eng.reason == REASON_AWAY
    eng.motion("office", "radar", True, 300)  # ghost while away
    eng.motion("office", "radar", False, 340)
    assert eng.room is None
    eng.home(True, 400)
    eng.motion("hall", "pir", True, 410)
    assert eng.room == "hall" and eng.reason == REASON_FIRST


def test_short_away_flap_is_ignored():
    eng = engine_in("office")
    eng.home(False, 100)
    eng.home(True, 150)
    eng.tick(400)
    assert eng.room == "office"


def test_phone_confirm_needs_quiet_room():
    eng = engine_in("toilet")
    eng.motion("toilet", "pir", True, 10)
    eng.motion("kitchen", "pir", True, 20)
    eng.phone("kitchen", "node", True, 30)
    assert eng.room == "toilet"


def test_phone_return_picks_latest_neighbour():
    eng = engine_in("living")
    eng.phone("office", "node_a", True, 1)
    eng.phone("living", "node_b", True, 2)
    eng.motion("hall", "pir", True, 100)
    eng.motion("hall", "pir", False, 103)
    eng.tick(170)
    assert eng.room == "living" and eng.reason == REASON_PHONE_RETURN


def test_away_without_tick():
    eng = engine_in("office")
    eng.home(False, 100)
    eng.motion("hall", "pir", True, 500)  # no tick in between
    assert eng.room is None
    eng.home(True, 600)
    eng.motion("hall", "pir2", True, 610)
    assert eng.room == "hall" and eng.reason == REASON_FIRST and eng.via == ()


def test_late_home_detection():
    eng = engine_in("office")
    eng.home(False, 100)
    eng.tick(300)
    eng.motion("hall", "pir", True, 1000)
    eng.motion("living", "radar", True, 1010)  # sits down, radar stays on
    eng.home(True, 1060)
    assert eng.room == "living" and eng.reason == REASON_FIRST


def test_quick_return_through_hall_still_on():
    eng = engine_in("office")
    eng.motion("office", "radar", True, 1)
    eng.motion("hall", "pir", True, 100)
    eng.motion("office", "radar", False, 101)
    eng.motion("bedroom", "pir", True, 110)
    eng.motion("bedroom", "pir", False, 140)
    eng.motion("office", "radar", True, 150)  # hall pir never went off
    assert eng.room == "office" and eng.via == ("hall",)


def test_candidate_confirmed_after_old_room_times_out():
    eng = engine_in("office")
    eng.motion("office", "pir", True, 400)
    eng.motion("kitchen", "pir", True, 500)
    eng.motion("office", "pir", False, 520)  # hold time ends, nobody there
    eng.activity("living", 530, "door")
    assert eng.room == "living" and eng.reason == REASON_CANDIDATE


def test_forget_unavailable_sensor():
    eng = engine_in("office")
    eng.motion("office", "radar", True, 1)
    eng.forget("radar")  # unavailable while on
    eng.motion("kitchen", "pir", True, 500)
    eng.activity("living", 530, "door")
    assert eng.room == "living"


def test_long_on_in_own_room_is_presence():
    eng = engine_in("office")
    eng.motion("office", "radar", True, 0)  # sitting for hours
    eng.motion("kitchen", "pir", True, 5000)
    eng.activity("living", 5030, "door")
    assert eng.room == "office" and eng.stuck_sensors(5030) == []


def test_stuck_sensor_elsewhere_is_reported_and_ignored():
    eng = engine_in("toilet")
    eng.motion("hall", "pir", True, 0)  # phantom that never goes off, person stays in the toilet
    assert eng.room == "hall"
    eng.activity("toilet", 10, "pir")
    assert eng.stuck_sensors(1799) == []
    assert eng.stuck_sensors(1800) == [("hall", "pir")]
    eng.activity("office", 2000, "radar")  # the hanging hall pir is no stepping stone any more
    assert eng.room == "toilet"


def test_short_visit_to_bedroom_and_back():
    eng = engine_in("office")
    eng.motion("hall", "pir", True, 100)
    eng.motion("bedroom", "pir", True, 105)
    eng.motion("office", "radar", True, 200)  # back after 95 s, hall and bedroom pir both still on
    assert eng.room == "office" and eng.via == ("hall",)


def test_away_before_any_room():
    e = RoomEngine(HOUSE)
    e.home(False, 0)
    e.tick(130)
    assert (e.room, e.reason) == (None, "away")


def test_no_stuck_report_while_away():
    e = RoomEngine(HOUSE)
    e.motion("office", "radar", True, 0)
    e.home(False, 10)
    e.tick(4000)
    assert e.room is None and e.stuck_sensors(4000) == []
