# room-tracking Specification

## Purpose

Der Kern bestimmt aus Bewegung, Türwechseln, Telefon-Signalen und dem Wegegraphen der Wohnung, in welchem Raum eine
Person ist. Er kennt keine gelernten Werte und kein Home Assistant: Jede Entscheidung folgt einer Regel mit einem Grund.

## Requirements

### Requirement: Betreten über einen Weg

Die Engine SHALL eine Aktivität (Bewegung oder Türwechsel) in Raum X sofort als neuen Raum übernehmen, wenn X der
aktuelle Raum ist, an ihn grenzt oder über Räume erreichbar ist, deren Aktivität innerhalb von `trail_window`
(Standard 120 s) und nach dem Betreten des aktuellen Raums begann, oder deren Melder noch an ist. Jede steigende
Flanke jedes Melders zählt. Ein Raum, den die Person vor weniger als `trailing_block` (Standard 75 s) verlassen hat,
SHALL NOT über einen Melder erreichbar sein, der nur noch vom Hinweg an ist; das gilt auch für den Raum zwei Schritte
zurück (Büro, Flur, Schlafzimmer). Schließt die Tür eines Raums, den die Person vor weniger als `trailing_block`
verlassen hat, SHALL das NOT zählen: Sie zieht die Tür hinter sich zu. Öffnen zählt immer. Bekannte Grenze: Kehrt die
Person in dieser Zeit durch die offene Tür zurück und schließt sie von innen, zählt auch das nicht; hat der Raum keinen
eigenen Melder, bleibt der Raum der Nachbarraum, bis das Telefon-Signal zurückholt oder die Tür wieder geht. Dieselbe Grenze gilt für Melder:
Ist die Person nach weniger als `trailing_block` wirklich zurück und der Flur-Melder noch vom Hinweg an, bleibt der andere Raum
stehen, bis ein Melder dazwischen neu auslöst oder ein zweiter Hinweis den Kandidaten bestätigt. Ein Melder, der länger als `stuck_after` (Standard 30 min) an ist, während die
Person in einem anderen Raum ist, gilt als hängend: Er SHALL NOT seinen Raum belegt halten, und `stuck_sensors()` SHALL
ihn melden. Gezählt wird ab dem Verlassen seines Raums, nicht ab dem Einschalten: Ein Radar, der beim Sitzen
stundenlang an war, hängt nicht in dem Moment, in dem die Person hinausgeht. `report_sensors()` SHALL davon nur die
nennen, die so länger als `report_after` (Standard 3 h) an sind. Im eigenen Raum ist langes An Anwesenheit.

#### Scenario: Tür hinter sich zuziehen
- **WHEN** die Person vom Wohnzimmer in den Flur geht und 5 s später die Wohnzimmertür schließt
- **THEN** bleibt der Raum Flur, und das Wohnzimmer wird kein Kandidat; öffnet die Tür 10 s später oder schließt sie
  80 s nach dem Verlassen, übernimmt das Wohnzimmer wieder. Ohne Raum (nach dem Heimkommen) setzt auch das Schließen den ersten
- Beleg: `tests/test_engine.py::test_door_closed_behind_is_no_step_back`,
  `test_closing_door_sets_the_first_room_after_coming_home`, `tests/test_init.py::test_door_closed_behind_is_no_step_back`

#### Scenario: Radar flattert hinter der Person
- **WHEN** die Person vom Büro über den Flur ins Schlafzimmer geht, der Flur-Melder noch an ist und der Büro-Radar
  20 s später noch einmal auslöst
- **THEN** bleibt der Raum Schlafzimmer, das Büro ist nur Kandidat; 80 s nach dem Verlassen führt derselbe Weg zurück
- Beleg: `tests/test_engine.py::test_echo_block_covers_the_room_two_steps_back`

#### Scenario: Melder im gerade verlassenen Raum flackert weiter
- **WHEN** die Person vom Bad über den Flur ins Büro geht, ein Heizlüfter den Bad-Melder weiter auslöst und der Flur-Melder 63 s nach
  dem Verlassen des Bads noch an ist
- **THEN** bleibt der Raum Büro, auch wenn der Bad-Melder danach weiter auslöst; löst der Flur neu aus, zählt das sofort
- Beleg: `tests/test_engine.py::test_flickering_sensor_behind_does_not_pull_back`

#### Scenario: Zurück nach einer Minute, Flur-Melder durchgehend an
- **WHEN** die Person vom Büro über den Flur ins Schlafzimmer geht und 60 s nach dem Verlassen wieder am Schreibtisch sitzt, ohne dass
  der Flur-Melder dazwischen ausging
- **THEN** bleibt der Raum Schlafzimmer mit Kandidat Büro (bekannte Grenze); die nächste Bewegung im Flur löst das auf
- Beleg: `tests/test_engine.py::test_real_return_within_the_block_waits_for_the_hall`

#### Scenario: Weg über einen Raum, dessen Bewegung zu alt ist
- **WHEN** der Flur vor 50 s Bewegung hatte und das Büro auslöst; oder vor 130 s
- **THEN** wird das Büro der Raum; im zweiten Fall nur Kandidat
- Beleg: `tests/test_engine.py::test_stepping_stone_needs_activity_within_the_trail_window`

#### Scenario: Radar im Durchgangsraum ist seit Stunden an
- **WHEN** die Person nach zwei Stunden im Wohnzimmer in die Küche geht und durch das Wohnzimmer zurück in den Flur,
  ohne dass der Wohnzimmer-Radar ausging
- **THEN** wird der Flur der Raum, über das Wohnzimmer
- Beleg: `tests/test_engine.py::test_radar_on_for_hours_still_bridges_right_after_leaving`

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
Ausnahmen ohne Kandidat: eine Bedienung von Hand, und kurz nach einem Neustart, solange im wiederhergestellten Raum nichts für die Person spricht (Grund `restored`,
Spec `ha-integration`, „Raum über einen Neustart“).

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

### Requirement: Bedienung von Hand
Bedient jemand etwas in Raum X (Rechner benutzt, Wiedergabe nach einer Pause fortgesetzt), SHALL die Engine X sofort übernehmen,
auch ohne Weg, bei belegtem aktuellen Raum und bei laufenden Medien, denn bei einer Person im Haus kann das nur sie sein. Solche
Signale kommen aber auch von selbst (ein Rechner wacht auf). Deshalb SHALL die Bedienung nur zählen, wenn in X im selben Moment
ein Melder an ist, der nicht hängt, oder das Telefon-Signal. Sonst zählt sie gar nicht, auch nicht als Kandidat. Ist die Person
weg oder wird der Raum nach einem Neustart noch gehalten, zählt sie nicht. Bekannte Grenze: Kommt der zweite Beleg erst nach der
Bedienung, zählt sie nicht nach.

#### Scenario: Heizlüfter löst die Melder im Bad aus
- **WHEN** der Raum Bad ist, dessen Melder immer wieder auslösen, der Büro-Radar an ist und der Rechner im Büro benutzt wird
- **THEN** ist der Raum Büro (Grund `action`), und weiteres Flackern im Bad holt die Person ohne Weg nicht zurück
- Beleg: `tests/test_engine.py::test_action_beats_a_busy_room_without_a_path`

#### Scenario: Rechner wacht von selbst auf
- **WHEN** der Raum Schlafzimmer ist und der Rechner „benutzt“ meldet, ohne dass im Büro ein Melder oder das Telefon-Signal an ist,
  oder der einzige Melder dort hängt
- **THEN** bleibt der Raum, und es gibt keinen Kandidaten
- Beleg: `tests/test_engine.py::test_action_needs_a_second_sign`, `test_action_ignores_a_hanging_sensor`

#### Scenario: Fernseher läuft weiter
- **WHEN** im Wohnzimmer der Fernseher läuft, der Büro-Radar an ist und der Rechner im Büro benutzt wird
- **THEN** ist der Raum Büro
- Beleg: `tests/test_engine.py::test_action_ends_the_hold_of_a_media_player`

#### Scenario: Bedienung im eigenen Raum, abwesend, nach einem Neustart
- **WHEN** die Person im Büro ist und dort den Rechner benutzt; oder weg ist; oder der Raum noch gehalten wird
- **THEN** verfällt im ersten Fall ein Kandidat anderswo, in den beiden anderen ändert sich nichts
- Beleg: `tests/test_engine.py::test_action_in_the_own_room_drops_the_candidate`, `test_action_while_away_or_held_counts_for_nothing`

### Requirement: Nachrechnung

`tools/replay.py` SHALL die Engine über einen gespeicherten Verlauf laufen lassen und Raumwechsel pro Tag,
direkte Wechsel ohne Weg und die Übereinstimmung mit stabilen Bermuda-Phasen ausgeben.

#### Scenario: Alter Verlauf

- **WHEN** `tools/replay.py` mit der Kopie der alten Datenbank läuft
- **THEN** gibt es keine Wechsel Büro ↔ Schlafzimmer ohne Flur/Bad oder Kandidatenbestätigung
- Beleg: Ausgabe von `tools/replay.py`, Zahlen im README

### Requirement: Laufende Medien halten den Raum

Spielt oder pausiert ein Mediaplayer im aktuellen Raum, SHALL die Engine den Raum nur über einen bestätigten
Kandidaten oder eine Bedienung von Hand in einem anderen Raum wechseln. Weg, Telefon-Signal und Rückkehr zum Telefon SHALL NOT den Raum wechseln. Ein Mediaplayer
SHALL NOT als Aktivität zählen, keinen Raum setzen und in einem Raum ohne die Person nichts bewirken,
außer beim Weiterspielen nach einer Pause (siehe „Bedienung von Hand“).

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
