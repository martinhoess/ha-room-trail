"""Replay recorded sensor history through the room engine.

Reads the raw intervals of an Area Occupancy Detection database copy (table `intervals`) and a JSON
mapping of entities to rooms, then prints room changes per day, how changes were made, and how often the
engine agrees with stable phases of a reference room sensor (for example a Bermuda area sensor).

    python3 -I tools/replay.py <area_occupancy.db> <mapping.json>

mapping.json:
    {"neighbors": {"hall": ["office", ...], ...},
     "motion": {"<entity_id>": "<room>", ...},       # on/off, rising edge is activity
     "door": {"<entity_id>": "<room>", ...},         # on = open; every change is a door moving
     "phone": {"<entity_id>": "<room>", ...},        # on = phone near
     "reference": {"entity_id": "<sensor>", "states": {"<state>": "<room>", ...}}}
"""

from __future__ import annotations

import importlib.util
import json
import sqlite3
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

# engine.py alone: the package __init__ needs Home Assistant, the engine does not
_spec = importlib.util.spec_from_file_location(
    "room_trail_engine", Path(__file__).resolve().parents[1] / "custom_components/room_trail/engine.py"
)
assert _spec and _spec.loader
_engine = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = _engine  # dataclasses look the module up by name
_spec.loader.exec_module(_engine)
RoomEngine = _engine.RoomEngine

STUCK = 1800  # motion on for longer than this is a stuck sensor, not a person
TICK = 5


def ts(text: str) -> float:
    return datetime.fromisoformat(text.replace(" ", "T")).timestamp()


def load(db: str, mapping: dict) -> tuple[list[tuple[float, int, str, str, bool]], list[tuple[float, float, str]]]:
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    rows = con.execute(
        "select distinct entity_id, state, start_time, end_time from intervals where aggregation_level='raw'"
    ).fetchall()
    events: list[tuple[float, int, str, str, bool]] = []
    reference: list[tuple[float, float, str]] = []
    ref = mapping["reference"]
    for entity, state, start, end in rows:
        a, b = ts(start), ts(end)
        if entity == ref["entity_id"]:
            if state in ref["states"]:
                reference.append((a, b, ref["states"][state]))
            continue
        for kind in ("motion", "phone", "door"):
            if entity in mapping[kind]:
                break
        else:
            continue
        if kind == "door":
            if state in ("on", "off"):  # unavailable/unknown are radio gaps, not a door moving
                events.append((a, 1, kind, entity, state == "on"))
        elif state == "on" and (kind != "motion" or b - a <= STUCK):
            # off before on at the same instant (order key 0), so a sensor never looks stuck
            events.append((a, 1, kind, entity, True))
            events.append((b, 0, kind, entity, False))
    events.sort()
    reference.sort()
    return events, reference


def replay(db: str, mapping_path: str) -> None:
    mapping = json.loads(Path(mapping_path).read_text())
    events, reference = load(db, mapping)
    eng = RoomEngine({k: set(v) for k, v in mapping["neighbors"].items()})
    timeline: list[tuple[float, str | None]] = []
    moves: Counter[tuple[str | None, str | None, str | None]] = Counter()
    clock = events[0][0]

    def note(now: float, before: str | None) -> None:
        if eng.room != before:
            timeline.append((now, eng.room))
            moves[(before, eng.room, eng.reason)] += 1

    for now, _, kind, entity, on in events:
        while clock + TICK < now:  # time rules fire between events
            clock += TICK
            before = eng.room
            eng.tick(clock)
            note(clock, before)
        clock = now
        before = eng.room
        room = mapping[kind][entity]
        if kind == "motion":
            eng.motion(room, entity, on, now)
        elif kind == "phone":
            eng.phone(room, entity, on, now)
        else:
            eng.door(room, not on, now, entity)
        note(now, before)

    days = (events[-1][0] - events[0][0]) / 86400
    print(f"Zeitraum {datetime.fromtimestamp(events[0][0]):%d.%m.} – {datetime.fromtimestamp(events[-1][0]):%d.%m.}"
          f" ({days:.1f} Tage), {len(events)} Ereignisse, {len(timeline)} Raumwechsel ({len(timeline) / days:.0f} pro Tag)")
    print("\nWechsel nach Regel:")
    for rule, n in Counter(r for (_, _, r), c in moves.items() for _ in range(c)).most_common():
        print(f"  {rule:13} {n}")
    main = set(ref_rooms := mapping["reference"]["states"].values())
    direct = {k: v for k, v in moves.items() if k[0] in main and k[1] in main}
    print("\nWechsel direkt zwischen Haupträumen (ohne Zwischenraum):")
    for (a, b, r), n in sorted(direct.items(), key=lambda kv: -kv[1]):
        print(f"  {a} -> {b} ({r}): {n}")

    # Agreement with stable reference phases (>= 10 min, 2 min trimmed at both ends).
    def room_at(t: float) -> str | None:
        lo, hi = 0, len(timeline)
        while lo < hi:
            mid = (lo + hi) // 2
            if timeline[mid][0] <= t:
                lo = mid + 1
            else:
                hi = mid
        return timeline[lo - 1][1] if lo else None

    tally: Counter[str] = Counter()
    for a, b, room in reference:
        if b - a < 600:
            continue
        t = a + 120
        while t < b - 120:
            got = room_at(t)
            tally["gleich" if got == room else ("anderer Hauptraum" if got in ref_rooms else "Neben-/Durchgangsraum")] += 60
            t += 60
    total = sum(tally.values()) or 1
    print("\nAbgleich mit stabilen Referenzphasen (Minuten):")
    for k, v in tally.most_common():
        print(f"  {k:22} {v / 60:7.0f}  {100 * v / total:5.1f} %")

    stays = [b[0] - a[0] for a, b in zip(timeline, timeline[1:]) if a[1] in main]
    short = sum(1 for s in stays if s < 60)
    print(f"\nAufenthalte in Haupträumen: {len(stays)}, davon unter 60 s: {short}")


if __name__ == "__main__":
    replay(sys.argv[1], sys.argv[2])
