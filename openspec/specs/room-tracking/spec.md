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
seinen Raum belegt halten, und `stuck_sensors()` SHALL ihn melden. `report_sensors()` SHALL davon nur die nennen, die seit dem Verlassen ihres Raums länger als `report_after` (Standard 3 h) an sind. Im eigenen Raum ist langes An Anwesenheit.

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

### Requirement: Laufende Medien halten den Raum

Spielt oder pausiert ein Mediaplayer im aktuellen Raum, SHALL die Engine den Raum nur über einen bestätigten
Kandidaten wechseln. Weg, Telefon-Signal und Rückkehr zum Telefon SHALL NOT den Raum wechseln. Ein Mediaplayer
SHALL NOT als Aktivität zählen, keinen Raum setzen und in einem Raum ohne die Person nichts bewirken.

#### Scenario: Küchenmelder sieht bis zur Couch

- **WHEN** die Person im Wohnzimmer ist, dort der Fernseher läuft und das Telefon-Signal an ist, und der Küchenmelder
  dreimal in vier Minuten anschlägt
- **THEN** bleibt der Raum Wohnzimmer, auch zwischen den Auslösungen
- Beleg: `tests/test_engine.py::test_media_holds_room_against_stray_neighbour`

#### Scenario: Pause und ab ins Bett

- **WHEN** der Fernseher pausiert, der Flur Bewegung meldet und kurz darauf das Schlafzimmer
- **THEN** ist der Flur erst Kandidat, danach ist der Raum Schlafzimmer
- Beleg: `tests/test_engine.py::test_media_paused_leave_via_hall_and_next_room`

#### Scenario: Telefon nebenan

- **WHEN** der Fernseher läuft und das Telefon-Signal in der angrenzenden Küche angeht, auch nach 200 s Stille
- **THEN** bleibt der Raum Wohnzimmer
- Beleg: `tests/test_engine.py::test_media_blocks_phone_moves`

#### Scenario: Fernseher in einem anderen Raum

- **WHEN** der Fernseher im Wohnzimmer läuft und die Person im Büro ist
- **THEN** setzt er keinen Raum, und der Weg über den Flur gilt sofort
- Beleg: `tests/test_engine.py::test_media_only_holds_its_own_room`

### Requirement: Ausgang aus dem Medienraum

Im Medienraum SHALL nur Bewegung oder eine Tür einen Kandidaten bestätigen, kein Telefon-Signal. Das Telefon-Signal
des Medienraums SHALL die Bestätigung nicht sperren, sein Knoten hört das Telefon oft noch nebenan. Ein noch
eingeschalteter Melder des Medienraums SHALL sie nur sperren, wenn der Hinweis aus dem Kandidaten oder einem Nachbarn
des Medienraums kommt oder später als `trail_window` nach dem Kandidaten.

#### Scenario: Telefon-Knoten hört weiter

- **WHEN** der Fernseher läuft, der Telefon-Knoten des Wohnzimmers an bleibt und Flur, dann Schlafzimmer Bewegung melden
- **THEN** ist der Raum Schlafzimmer
- Beleg: `tests/test_engine.py::test_media_phone_node_still_hears_the_phone`

#### Scenario: Telefon nebenan bestätigt keinen Fehlauslöser

- **WHEN** der Fernseher läuft, der Küchenmelder die Couch sieht und danach ein Telefon-Knoten der Küche das Telefon hört
- **THEN** bleibt der Raum Wohnzimmer
- Beleg: `tests/test_engine.py::test_media_phone_next_door_does_not_confirm_stray_candidate`

#### Scenario: Melder im Medienraum noch an

- **WHEN** der Fernseher pausiert, der Melder im Wohnzimmer beim Aufstehen noch an ist und Flur, dann Schlafzimmer Bewegung melden
- **THEN** ist der Raum Schlafzimmer, denn ein Hinweis zwei Räume weiter belegt den Weg; ein zweiter Hinweis in der angrenzenden
  Küche bestätigt dagegen nicht, solange der Wohnzimmer-Melder an ist
- Beleg: `tests/test_engine.py::test_media_room_sensor_still_on_when_leaving`, `tests/test_engine.py::test_media_room_sensor_on_blocks_confirm_next_door`,
  `tests/test_engine.py::test_media_room_busy_two_strays_minutes_apart`
