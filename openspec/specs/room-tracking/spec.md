# room-tracking Specification

## Purpose

TBD - created by archiving change add-room-engine. Update Purpose after archive.

## Requirements

### Requirement: Betreten über einen Weg

Die Engine SHALL eine Aktivität (Bewegung oder Türwechsel) in Raum X sofort als neuen Raum übernehmen, wenn X der
aktuelle Raum ist, an ihn grenzt oder über Räume erreichbar ist, deren Aktivität innerhalb von `trail_window`
(Standard 120 s) und nach dem Betreten des aktuellen Raums begann, oder deren Melder noch an ist. Jede steigende
Flanke jedes Melders zählt. In den ersten `trailing_block` (Standard 45 s) nach einem Wechsel SHALL NOT der zuletzt
verlassene Raum über einen Melder erreichbar sein, der nur noch vom Hinweg an ist. Ein Melder, der länger als
`stuck_after` (Standard 30 min) an ist, während die Person in einem anderen Raum ist, gilt als hängend: Er SHALL NOT
seinen Raum belegt halten, und `stuck_sensors()` SHALL ihn melden. Im eigenen Raum ist langes An Anwesenheit.

#### Scenario: Kurzer Abstecher ins Schlafzimmer

- **WHEN** der Raum über Flur → Schlafzimmer gewechselt hat, beide Melder noch an sind und 95 s später der Büro-Radar
  anschlägt
- **THEN** ist der Raum Büro
- Beleg: `tests/test_engine.py::test_short_visit_to_bedroom_and_back`

#### Scenario: Hängender Melder

- **WHEN** der Flur-Melder seit 30 min an ist, während die Person im WC ist
- **THEN** meldet die Engine ihn als hängend, und er dient nicht mehr als Zwischenraum
- Beleg: `tests/test_engine.py::test_stuck_sensor_elsewhere_is_reported_and_ignored`

#### Scenario: Langes Sitzen

- **WHEN** der Büro-Radar stundenlang an ist und die Person im Büro ist
- **THEN** gilt er nicht als hängend und hält das Büro belegt
- Beleg: `tests/test_engine.py::test_long_on_in_own_room_is_presence`

#### Scenario: Vom Büro über den Flur ins Wohnzimmer

- **WHEN** der Raum Büro ist, der Flur Bewegung meldet und 20 s später die Wohnzimmertür wechselt
- **THEN** ist der Raum erst Flur, dann Wohnzimmer, jeweils ohne Wartezeit
- Beleg: `tests/test_engine.py::test_walk_via_hall`

#### Scenario: Der Weg hinein ist nicht der Weg hinaus

- **WHEN** der Raum über Flur → Schlafzimmer gewechselt hat und danach der Büro-Radar noch einmal anschlägt
- **THEN** bleibt der Raum Schlafzimmer
- Beleg: `tests/test_engine.py::test_way_in_is_not_way_out`

#### Scenario: Sprung durch die Wand

- **WHEN** der Raum Schlafzimmer ist und das Büro Bewegung meldet, ohne dass Flur oder Bad in den letzten 120 s
  Aktivität hatten
- **THEN** bleibt der Raum Schlafzimmer, das Büro wird als offener Kandidat geführt
- Beleg: `tests/test_engine.py::test_wall_jump_rejected`

### Requirement: Kandidat ohne Weg

Aktivität in einem nicht erreichbaren Raum SHALL einen Kandidaten anlegen. Die Engine SHALL ihn übernehmen, wenn
innerhalb von `pending_window` (Standard 180 s) ein unabhängiger Hinweis kommt (ein anderer Melder im Kandidaten,
Aktivität in einem Nachbarn des Kandidaten oder sein Telefon-Signal), der aktuelle Raum seit dem Kandidaten still
war und sein Telefon-Signal aus ist. Derselbe Melder ein zweites Mal SHALL NOT bestätigen. Sonst verfällt er.

#### Scenario: Flurmelder hat versagt

- **WHEN** der Raum Büro ist, die Küche ohne Flurbewegung Bewegung meldet und 30 s später die Wohnzimmertür wechselt
- **THEN** ist der Raum Wohnzimmer
- Beleg: `tests/test_engine.py::test_missed_transit_confirmed`

#### Scenario: Einzelner Fehlauslöser

- **WHEN** der Raum Schlafzimmer ist und das Büro nachts einmal kurz Bewegung meldet
- **THEN** bleibt der Raum Schlafzimmer und der Kandidat verfällt nach 180 s
- Beleg: `tests/test_engine.py::test_phantom_dropped`

#### Scenario: Flatternder Melder

- **WHEN** der Raum Wohnzimmer ist und der Büro-Radar zweimal kurz hintereinander anschlägt
- **THEN** bleibt der Raum Wohnzimmer
- Beleg: `tests/test_engine.py::test_same_sensor_twice_is_no_proof`

#### Scenario: Aktiver Raum schließt andere aus

- **WHEN** der Raum WC ist, das WC weiter Bewegung meldet und zwei Küchenmelder anschlagen
- **THEN** bleibt der Raum WC
- Beleg: `tests/test_engine.py::test_busy_room_blocks_candidate`

### Requirement: Telefon-Signal

Ein Telefon-Signal in Raum X SHALL wie eine Aktivität zählen, wenn X erreichbar ist. Steht der aktuelle Raum seit
`phone_return` (Standard 60 s) still und meldet ein angrenzender Raum das Telefon, SHALL die Engine dorthin
zurückkehren.

#### Scenario: Übersprechen des Flurmelders

- **WHEN** der Raum Wohnzimmer ist (Telefon-Signal an), der Flur einmal Bewegung meldet und danach 60 s nichts
- **THEN** ist der Raum erst Flur und danach wieder Wohnzimmer
- Beleg: `tests/test_engine.py::test_phone_return`

### Requirement: Niemand zuhause

Meldet die Person seit `away_delay` (Standard 120 s) „nicht zuhause“, SHALL der Raum `None` sein. Danach
übernimmt die Engine die nächste Aktivität ohne Wegeprüfung.

#### Scenario: Heimkommen

- **WHEN** die Person nach Abwesenheit heimkommt und der Flur Bewegung meldet
- **THEN** ist der Raum Flur
- Beleg: `tests/test_engine.py::test_away_and_back`

### Requirement: Nachrechnung

`tools/replay.py` SHALL die Engine über einen gespeicherten Verlauf laufen lassen und Raumwechsel pro Tag,
direkte Wechsel ohne Weg und die Übereinstimmung mit stabilen Bermuda-Phasen ausgeben.

#### Scenario: Alter Verlauf

- **WHEN** `tools/replay.py` mit der Kopie der alten Datenbank läuft
- **THEN** gibt es keine Wechsel Büro ↔ Schlafzimmer ohne Flur/Bad oder Kandidatenbestätigung
- Beleg: Ausgabe von `tools/replay.py`, Zahlen im README
