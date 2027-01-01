"""Scenarios of openspec room-tracking, one test each."""

from custom_components.room_trail.engine import (
    REASON_ACTION,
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


def test_door_closed_behind_is_no_step_back():
    eng = engine_in("living")
    eng.motion("hall", "pir", True, 100)
    eng.door("living", True, 105, "door")  # pulled shut behind us
    assert eng.room == "hall" and eng.candidate is None
    eng.door("living", False, 115, "door")  # opened again: coming back
    assert eng.room == "living" and eng.reason == REASON_PATH
    eng.motion("hall", "pir", False, 116)
    eng.motion("bedroom", "pir", True, 118)  # out of reach: a candidate
    assert eng.candidate is not None
    eng.door("living", True, 120, "door")  # shut from inside: activity in our own room
    assert eng.room == "living" and eng.candidate is None
    eng.motion("hall", "pir", True, 300)
    eng.motion("hall", "pir", False, 310)
    eng.door("living", True, 380, "door")  # 80 s after leaving, closing counts again
    assert eng.room == "living"


def test_closing_door_sets_the_first_room_after_coming_home():
    eng = engine_in("living")
    eng.home(False, 100)
    eng.tick(230)
    assert eng.room is None
    eng.home(True, 240)
    eng.door("living", True, 250, "door")  # no room yet: nobody left through this door
    assert eng.room == "living" and eng.reason == REASON_FIRST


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


def test_echo_block_covers_the_room_two_steps_back():
    eng = engine_in("office")
    eng.motion("hall", "pir", True, 100)
    eng.motion("bedroom", "pir", True, 110)
    eng.motion("office", "radar", True, 130)  # the hall pir is still on from the way in, the radar echoes
    assert eng.room == "bedroom" and eng.candidate is not None and eng.candidate.room == "office"
    eng.motion("office", "radar", False, 135)
    eng.motion("office", "radar", True, 180)  # 80 s after leaving the office the block is over: a real way back
    assert eng.room == "office"


def test_flickering_sensor_behind_does_not_pull_back():
    """A fan heater keeps setting off the bath sensor after the person left; the hall is still on from the way out."""
    eng = engine_in("bath")
    eng.motion("bath", "pir", True, 1)
    eng.motion("hall", "pir", True, 100)
    eng.motion("office", "radar", True, 159)
    eng.motion("bath", "pir", False, 160)
    eng.motion("bath", "pir", True, 163)
    assert eng.room == "office" and eng.candidate is not None and eng.candidate.room == "bath"
    eng.motion("hall", "pir", False, 164)
    for t in range(170, 800, 20):
        eng.motion("bath", "pir", False, t)
        eng.motion("bath", "pir", True, t + 10)
        eng.tick(t + 15)
        assert eng.room == "office"
    eng.motion("hall", "pir", True, 810)  # really walking back
    eng.motion("bath", "pir", False, 812)
    eng.motion("bath", "pir", True, 815)
    assert eng.room == "bath"


def test_real_return_within_the_block_waits_for_the_hall():
    """The price of the block: back after a minute with the hall sensor on all the time looks like an echo."""
    eng = engine_in("office")
    eng.motion("hall", "pir", True, 100)
    eng.motion("bedroom", "pir", True, 110)
    eng.motion("bedroom", "pir", False, 130)
    eng.motion("office", "radar", True, 160)
    assert eng.room == "bedroom" and eng.candidate is not None and eng.candidate.room == "office"
    eng.motion("hall", "pir", False, 165)
    eng.motion("hall", "pir", True, 400)
    eng.motion("office", "radar", False, 401)
    eng.motion("office", "radar", True, 405)
    assert eng.room == "office"


def test_stepping_stone_needs_activity_within_the_trail_window():
    eng = engine_in("bedroom")
    eng.motion("bedroom", "pir", True, 0)  # stays on: the bedroom is busy
    eng.media("bedroom", "tv", True)  # anchored: the walk through the hall moves nobody
    eng.motion("hall", "pir", True, 100)
    eng.motion("hall", "pir", False, 105)
    eng.media("bedroom", "tv", False)
    eng.motion("office", "radar", True, 150)  # hall stepped 50 s ago: reachable over it
    assert eng.room == "office" and eng.via == ("hall",)
    eng = engine_in("bedroom")
    eng.motion("bedroom", "pir", True, 0)
    eng.media("bedroom", "tv", True)
    eng.motion("hall", "pir", True, 100)
    eng.motion("hall", "pir", False, 105)
    eng.media("bedroom", "tv", False)
    eng.motion("office", "radar", True, 230)  # 130 s: outside trail_window, only a candidate
    assert eng.room == "bedroom" and eng.candidate is not None and eng.candidate.room == "office"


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
    eng.motion("office", "radar", True, 180)  # hall pir never went off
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


def test_radar_on_for_hours_still_bridges_right_after_leaving():
    eng = engine_in("living")
    eng.motion("living", "radar", True, 0)  # sitting there for two hours
    eng.motion("kitchen", "pir", True, 7200)
    eng.motion("kitchen", "pir", False, 7210)
    eng.motion("hall", "pir", True, 7260)  # back through the living room, its radar never went off
    assert eng.room == "hall" and eng.via == ("living",)


def test_stuck_sensor_elsewhere_is_reported_and_ignored():
    eng = engine_in("toilet")
    eng.motion("hall", "pir", True, 0)  # phantom that never goes off, person stays in the toilet
    assert eng.room == "hall"
    eng.activity("toilet", 10, "pir")
    assert eng.stuck_sensors(1809) == []  # counted from leaving the hall at 10
    assert eng.stuck_sensors(1810) == [("hall", "pir")]
    assert eng.report_sensors(10809) == []
    assert eng.report_sensors(10810) == ["pir"]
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


def test_report_counts_from_leaving_the_room():
    eng = engine_in("office")
    eng.motion("office", "radar", True, 0)  # on for hours while the person sits there
    eng.motion("hall", "pir", True, 11000)
    assert eng.room == "hall" and eng.stuck_sensors(11001) == []  # stepping out does not make it hang
    assert eng.stuck_sensors(12800) == [("office", "radar")] and eng.report_sensors(12800) == []
    eng.motion("hall", "pir", False, 11010)
    assert eng.report_sensors(21799) == [] and eng.report_sensors(21800) == ["radar"]
    eng.activity("office", 21900, "door")  # back in the room: presence explains the on
    assert eng.room == "office" and eng.report_sensors(21901) == []
    eng.motion("hall", "pir", True, 22000)
    assert eng.room == "hall" and eng.report_sensors(22001) == [] and eng.report_sensors(32800) == ["radar"]


def test_no_stuck_report_while_away():
    e = RoomEngine(HOUSE)
    e.motion("office", "radar", True, 0)
    e.home(False, 10)
    e.tick(4000)
    assert e.room is None and e.stuck_sensors(4000) == []


def test_media_holds_room_against_stray_neighbour():
    """The kitchen PIR sees the couch: three edges while the TV plays do not move the person."""
    eng = engine_in("living")
    eng.phone("living", "node", True, 5)
    eng.media("living", "tv", True)
    for at in (100, 127, 266):
        eng.motion("kitchen", "pir", True, at)
        assert eng.room == "living"
        eng.motion("kitchen", "pir", False, at + 20)
        eng.tick(at + 90)
        assert eng.room == "living"
    eng.tick(400)
    assert eng.room == "living"


def test_media_paused_leave_via_hall_and_next_room():
    eng = engine_in("living")
    eng.media("living", "tv", True)
    eng.motion("hall", "pir", True, 100)
    assert eng.room == "living" and eng.candidate is not None and eng.candidate.room == "hall"
    eng.motion("hall", "pir", False, 104)
    eng.motion("bedroom", "pir", True, 110)  # next to the candidate: confirmed
    assert eng.room == "bedroom" and eng.reason == REASON_CANDIDATE


def test_media_only_holds_its_own_room():
    eng = RoomEngine(HOUSE)
    eng.media("living", "tv", True)
    assert eng.room is None  # never sets a room
    eng.activity("office", 10)
    eng.motion("hall", "pir", True, 100)
    assert eng.room == "hall" and eng.reason == REASON_PATH
    eng.media("living", "tv", False)
    eng.activity("living", 110)
    eng.media("living", "tv", True)
    eng.media("living", "tv", False)  # stopped: the neighbour is taken at once again
    eng.motion("kitchen", "pir", True, 200)
    assert eng.room == "kitchen" and eng.reason == REASON_PATH


def test_media_phone_node_still_hears_the_phone():
    """The media room's phone node hears the phone through the wall: hall, then bedroom still moves the person."""
    eng = engine_in("living")
    eng.phone("living", "node", True, 5)
    eng.media("living", "tv", True)
    eng.motion("hall", "pir", True, 100)
    eng.motion("hall", "pir", False, 104)
    eng.motion("bedroom", "radar", True, 110)
    assert eng.room == "bedroom" and eng.reason == REASON_CANDIDATE


def test_media_blocks_phone_moves():
    eng = engine_in("living")
    eng.media("living", "tv", True)
    eng.phone("kitchen", "node", True, 10)  # reachable, would be a move
    assert eng.room == "living"
    eng.tick(200)  # own room quiet, phone next door: no return either
    assert eng.room == "living"


def test_media_phone_next_door_does_not_confirm_stray_candidate():
    eng = engine_in("living")
    eng.phone("living", "node", True, 5)
    eng.media("living", "tv", True)
    eng.motion("kitchen", "pir", True, 100)  # sees the couch
    eng.phone("kitchen", "node", True, 130)  # hears the phone on the couch
    assert eng.room == "living"


def test_media_room_sensor_still_on_when_leaving():
    eng = engine_in("living")
    eng.media("living", "tv", True)
    eng.motion("living", "pir", True, 90)  # stays on for a while after getting up
    eng.motion("hall", "pir", True, 93)
    eng.motion("bedroom", "radar", True, 98)  # two rooms away: the walk is proven
    assert eng.room == "bedroom" and eng.reason == REASON_CANDIDATE


def test_media_room_sensor_on_blocks_confirm_next_door():
    eng = engine_in("living")
    eng.media("living", "tv", True)
    eng.motion("living", "pir", True, 90)
    eng.motion("kitchen", "pir", True, 93)
    eng.motion("kitchen", "door", True, 98)  # second sign, but next to the busy media room
    assert eng.room == "living"


def test_media_room_busy_two_strays_minutes_apart():
    eng = engine_in("living")
    eng.media("living", "tv", True)
    eng.motion("living", "radar", True, 1)  # sitting, on all the time
    eng.motion("kitchen", "pir", True, 100)  # sees the couch
    eng.motion("bath", "pir", True, 270)  # unrelated, long after
    assert eng.room == "living"


def test_action_beats_a_busy_room_without_a_path():
    """A fan heater keeps the bath sensors busy; using the computer next to the office radar wins."""
    eng = engine_in("bath")
    eng.motion("bath", "stuck", True, 1)
    eng.motion("office", "radar", True, 300)
    assert eng.room == "bath"
    eng.action("office", 310)
    assert eng.room == "office" and eng.reason == REASON_ACTION and eng.candidate is None
    eng.motion("bath", "pir", True, 320)  # keeps flickering, no path back
    eng.motion("bath", "pir", False, 330)
    eng.motion("bath", "pir", True, 340)
    assert eng.room == "office"


def test_action_needs_a_second_sign():
    """A computer that wakes up on its own moves nobody, not even as a candidate."""
    eng = engine_in("bedroom")
    eng.action("office", 100)
    assert eng.room == "bedroom" and eng.candidate is None
    eng.motion("office", "radar", True, 110)
    eng.motion("office", "radar", False, 150)
    eng.action("office", 160)  # the radar was on, but is not any more
    assert eng.room == "bedroom"
    eng.phone("office", "node", True, 300)  # the candidate from 110 is gone, the phone alone moves nobody
    assert eng.room == "bedroom"
    eng.action("office", 310)
    assert eng.room == "office" and eng.reason == REASON_ACTION


def test_action_ignores_a_hanging_sensor():
    eng = engine_in("office")
    eng.motion("office", "radar", True, 1)
    eng.motion("hall", "pir", True, 100)
    eng.action("office", 100 + 1800)  # on alone for 30 min: the radar hangs and agrees with nothing
    assert eng.room == "hall"


def test_action_ends_the_hold_of_a_media_player():
    eng = engine_in("living")
    eng.media("living", "tv", True)
    eng.motion("office", "radar", True, 100)
    eng.action("office", 105)
    assert eng.room == "office"


def test_action_in_the_own_room_drops_the_candidate():
    eng = engine_in("office")
    eng.phone("office", "node", True, 1)
    eng.motion("kitchen", "pir", True, 100)
    assert eng.candidate is not None
    eng.action("office", 110)
    assert eng.room == "office" and eng.reason == REASON_FIRST and eng.candidate is None


def test_action_while_away_or_held_counts_for_nothing():
    eng = engine_in("office")
    eng.phone("living", "node", True, 1)
    eng.home(False, 100)
    eng.action("living", 230)
    assert eng.room == "office"  # the next tick clears it, the action did not move it
    eng.tick(231)
    assert eng.room is None and eng.reason == REASON_AWAY
    eng = RoomEngine(HOUSE)
    eng.restore("office", 0)
    eng.seen_on("living", "node", 1, True)
    eng.action("living", 2)
    assert eng.room == "office"
