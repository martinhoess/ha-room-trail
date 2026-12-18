## ADDED Requirements

### Requirement: Einrichtung je Person und Raum
Ein Eintrag gehört zu genau einer Person. Jeder Raum ist ein Untereintrag mit einem Bereich, der in diesem Eintrag nur
einmal vorkommt. Ein Raum kann sich nicht selbst als Nachbarn haben. Ändern sich die Räume, lädt der Eintrag neu und
der Kern beginnt ohne Raum.

#### Scenario: Person doppelt
- **WHEN** für dieselbe Person ein zweiter Eintrag angelegt wird
- **THEN** bricht der Dialog mit `already_configured` ab
- Beleg: `tests/test_config_flow.py::test_user_flow`

#### Scenario: Bereich doppelt, Raum als eigener Nachbar
- **WHEN** ein Raum mit einem schon vergebenen Bereich angelegt wird, oder ein Raum sich selbst als Nachbarn nennt
- **THEN** meldet der Dialog den Fehler am Feld Bereich, beziehungsweise entfernt den Raum aus seinen Nachbarn
- Beleg: `tests/test_config_flow.py::test_room_subentry`

#### Scenario: Raum entfernt
- **WHEN** ein Raum-Untereintrag gelöscht wird
- **THEN** verschwindet sein Belegt-Sensor aus der Entitätsliste, die anderen bleiben
- Beleg: `tests/test_config_flow.py::test_removed_room_drops_its_sensor`

### Requirement: Zustände in den Kern
Melder und Telefon-Knoten gehen mit jedem echten Wechsel an oder aus in den Kern. `unavailable` und `unknown`
vergessen den Melder. Ein Türkontakt zählt bei jedem Wechsel zwischen zwei gültigen Zuständen als Bewegung, die
Rückkehr aus `unavailable` nicht. Die Person schaltet zwischen zuhause und abwesend. Alle 5 s läuft der Takt des Kerns.

#### Scenario: Weg über den Flur
- **WHEN** der Büro-Melder angeht, dann der Flur, dann die Wohnzimmertür
- **THEN** zeigt der Sensor „Raum“ das Wohnzimmer mit Grund `path`, der Belegt-Sensor Wohnzimmer ist an, Büro aus
- Beleg: `tests/test_init.py::test_walk_and_occupancy`

#### Scenario: Sprung durch die Wand, Tür kommt aus unavailable zurück
- **WHEN** die Küche ohne Flur meldet und danach die Wohnzimmertür von `unavailable` auf `off` geht
- **THEN** bleibt der Raum Büro, die Küche steht als Kandidat im Attribut
- Beleg: `tests/test_init.py::test_wall_jump_and_unavailable`

#### Scenario: Abwesend
- **WHEN** die Person länger als 120 s nicht zuhause ist
- **THEN** zeigt der Sensor „Raum“ `not_home`
- Beleg: `tests/test_init.py::test_not_home`

### Requirement: Telefon über Bluetooth-Scanner
Hat der Eintrag einen Bluetooth-Tracker, gilt sein Attribut `source` als Telefon-Signal des Raums, dem dieser
Scanner zugeordnet ist, solange der Tracker `home` ist. Wechselt der Scanner, verliert der alte Raum das Signal.
Wie jedes Telefon-Signal bestätigt es nur und versetzt die Person nie durch eine Wand. Die Person bleibt im
Eintrag fest, der Tracker lässt sich nachträglich ändern.

#### Scenario: Scanner wechselt
- **WHEN** das Telefon zuerst am Küchen-Scanner hängt, während die Person im Büro ist, dann nach dem Flur am
  Wohnzimmer-Scanner, dann wieder an der Küche, dann verloren geht
- **THEN** bleibt erst das Büro, dann folgen Wohnzimmer (Grund `phone`) und Küche, und der Verlust ändert nichts
- Beleg: `tests/test_init.py::test_bluetooth_scanner_is_a_phone_signal`

#### Scenario: Tracker nachtragen
- **WHEN** der Eintrag neu konfiguriert wird, einmal mit anderer Person, einmal mit Tracker
- **THEN** bricht der Dialog mit `person_changed` ab, beziehungsweise speichert den Tracker und lädt neu
- Beleg: `tests/test_config_flow.py::test_reconfigure_adds_tracker_keeps_person`

### Requirement: Hängende Melder als Reparatur-Hinweis
Meldet der Kern einen hängenden Melder, legt die Hülle einen Reparatur-Hinweis je Melder an und nennt ihn im
Attribut `stuck_sensors`. Geht der Melder aus, verschwindet der Hinweis.

#### Scenario: Radar bleibt nach dem Gehen an
- **WHEN** der Büro-Radar 30 min an ist, während die Person im Wohnzimmer ist, und später ausgeht
- **THEN** gibt es erst einen Hinweis `stuck_<eintrag>_<melder>`, nach dem Aus keinen mehr
- Beleg: `tests/test_init.py::test_stuck_sensor_issue`
