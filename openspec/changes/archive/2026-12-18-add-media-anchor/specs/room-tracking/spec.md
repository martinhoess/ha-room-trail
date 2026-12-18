## ADDED Requirements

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
