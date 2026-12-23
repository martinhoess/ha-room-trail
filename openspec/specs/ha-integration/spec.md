# ha-integration Specification

## Purpose

Die Hülle bringt den Kern nach Home Assistant: Einrichtung je Person und Raum im Dialog, Zustände der Melder in den
Kern, ein Sensor „Raum“ und je Raum ein Belegt-Sensor, dazu Reparatur-Hinweise für hängende und fehlende Melder.

## Requirements

### Requirement: Einrichtung je Person und Raum
Ein Eintrag gehört zu genau einer Person. Jeder Raum ist ein Untereintrag mit einem Bereich, der in diesem Eintrag nur
einmal vorkommt. Ein Raum kann sich nicht selbst als Nachbarn haben. Jede Entität gehört zu genau einem Raum und hat
dort genau eine Rolle (Melder, Tür, Telefon oder Mediaplayer); der Dialog prüft das über alle Felder. Ein neuer
Belegt-Sensor bekommt die ID `binary_sensor.<person>_room_<bereichs-id>`, damit alle Räume einen gemeinsamen Präfix
haben; bestehende Sensoren behalten ihre ID. Ändern sich die Räume, lädt der Eintrag neu und der Kern beginnt ohne Raum.

#### Scenario: Melder in zweiter Rolle
- **WHEN** der Flur-Melder im Bad als Türkontakt eingetragen wird; oder derselbe Sensor im Bad als Melder und als Telefon
- **THEN** meldet der Dialog `used_in_other_room` am Feld Türkontakte, beziehungsweise `used_twice` am Feld Telefon
- Beleg: `tests/test_config_flow.py::test_sensor_in_two_rooms_refused_and_area_rename_followed`

#### Scenario: Vorhandener Belegt-Sensor
- **WHEN** der Belegt-Sensor eines Raums schon mit eigener ID im Register steht
- **THEN** behält er sie
- Beleg: `tests/test_init.py::test_existing_occupancy_sensor_keeps_its_id`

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
vergessen den Melder. Taucht ein Melder ohne echten Wechsel mit `on` auf (beim Start, nach `unavailable`), zählt er
nur als „an“ und ist kein Schritt. Ausnahme: Gibt es noch keinen Raum, setzt er den ersten. Beim Start setzt ihn der
neueste eingeschaltete Melder, der kürzer als 30 min an ist; sind alle älter, der neueste überhaupt (Radar am
Schreibtisch bei einem Neuladen). Nach einem echten Neustart von Home Assistant kennt Room Trail das Alter der Melder nicht; dann
setzt der erste, der sich mit `on` zurückmeldet, den ersten Raum. Bekannte Grenze: Kommt die Person heim und ein
Melder ist fälschlich an, setzt er den ersten Raum, bis ein Melder in einem Nachbarraum anschlägt; aus einem nicht
angrenzenden Raum erst, wenn der falsche Melder aus ist. Room Trail kann einen falschen nicht von einem echten unterscheiden. Ausnahme Batterie-Melder: War ein Melder der Klasse
`motion` länger als 5 min `unavailable` oder `unknown` und meldet sich mit `on`, ist das Bewegung und zählt als Schritt;
solche PIRs senden nur bei Bewegung und gelten dazwischen als nicht verfügbar. Radar- und Präsenzmelder (`occupancy`,
`presence`) schlafen nicht und bleiben bei der Regel oben. Ein
Türkontakt geht bei jedem Wechsel zwischen zwei gültigen Zuständen als „geöffnet“ oder „geschlossen“ in den Kern (`on` ist
offen) und zählt dort als Bewegung, außer beim Zuziehen hinter sich (Spec `room-tracking`); die Rückkehr aus `unavailable` zählt
nicht. Die Person schaltet zwischen zuhause und abwesend. Ist sie beim Start abwesend oder taucht ihre Entität erst
später als abwesend auf, gilt das sofort, ohne die Frist fürs Weggehen: Ein eingeschalteter Melder setzt dann keinen
Raum. Alle 5 s läuft der Takt des Kerns.

#### Scenario: Neuladen, während niemand zuhause ist
- **WHEN** die Person `not_home` ist, ein Küchen-Melder an ist und der Eintrag startet; oder die Person-Entität erst
  nach dem Start mit `not_home` auftaucht
- **THEN** zeigt der Sensor „Raum“ sofort `not_home`, der Belegt-Sensor der Küche ist aus
- Beleg: `tests/test_init.py::test_away_at_setup_with_a_sensor_on_sets_no_room`, `test_person_turning_up_late_as_not_home`

#### Scenario: Kurzer Aussetzer, Tür meldet sich offen zurück
- **WHEN** ein Melder der Klasse `motion` nach 2 min `unavailable` mit `on` zurückkommt; oder ein Türkontakt aus
  `unavailable` mit `on`
- **THEN** ändert sich der Raum nicht
- Beleg: `tests/test_init.py::test_short_outage_of_a_pir_is_no_step`, `test_door_back_from_unavailable_open_is_no_move`

#### Scenario: Melder kommt nach dem Start mit on, hängender Melder beim Start
- **WHEN** nach dem Einrichten der Büro-Radar von `unavailable` auf `on` geht; oder beim Start der Büro-Radar seit
  2 h an ist und der Küchen-Melder frisch
- **THEN** wird das Büro der erste Raum; im zweiten Fall die Küche
- Beleg: `tests/test_init.py::test_sensor_turning_up_on_after_setup`, `test_stuck_at_start_does_not_take_the_room`

#### Scenario: Schlafender Batterie-Melder wacht mit Bewegung auf
- **WHEN** die Person im Büro ist und der Flur-Melder nach 10 min `unavailable` mit `on` zurückkommt
- **THEN** wechselt der Raum über den Weg in den Flur
- Beleg: `tests/test_init.py::test_sleeping_sensor_wakes_with_motion`, `test_radar_back_after_long_outage_is_no_step`

#### Scenario: Zwei frische Melder, ein alter allein
- **WHEN** beim Start der Büro-Radar seit 10 min und der Flur-Melder seit 5 s an ist; oder nur der Büro-Radar seit 1 h
- **THEN** ist der erste Raum der Flur; im zweiten Fall das Büro
- Beleg: `tests/test_init.py::test_newest_sensor_at_start_wins`, `test_long_on_radar_alone_at_start_is_presence`,
  `test_phone_newer_than_radar_at_start` (ein Telefon-Knoten setzt nie den ersten Raum)

#### Scenario: Rückkehr aus unavailable mit Raum
- **WHEN** die Person im Flur ist und der Büro-Radar von `unavailable` mit `on` zurückkommt
- **THEN** bleibt der Raum Flur; erst der nächste echte Wechsel zählt
- Beleg: `tests/test_init.py::test_back_from_unavailable_is_no_step`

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

### Requirement: Umbenannte und fehlende Entitäten
Bekommt eine beobachtete Entität (Melder, Tür, Telefon-Knoten, Mediaplayer, Person, Bluetooth-Tracker) eine neue ID,
SHALL der Eintrag die neue ID übernehmen und neu laden. Gibt es eine beobachtete Entität nicht mehr (kein Zustand und
kein Registereintrag), SHALL ein Reparatur-Hinweis `missing_<eintrag>` sie nennen, geprüft nach dem Start von Home
Assistant, wenn ein Zustand verschwindet oder wiederkommt und wenn ein Registereintrag gelöscht wird. Sonst fiele ihr Raum still aus.

#### Scenario: Flur-Melder wird umbenannt, Fernseher fehlt
- **WHEN** der Flur-Melder im Register eine neue ID bekommt und der eingetragene Mediaplayer nicht existiert
- **THEN** steht die neue ID im Raum-Untereintrag und setzt den Raum, und der Hinweis nennt den Mediaplayer, bis es ihn gibt
- Beleg: `tests/test_init.py::test_renamed_entity_is_followed_and_a_missing_one_reported`

### Requirement: Telefon über Bluetooth-Scanner
Hat der Eintrag einen Bluetooth-Tracker, gilt sein Attribut `source` als Telefon-Signal des Raums, dem dieser
Scanner zugeordnet ist, solange der Tracker `home` ist. Wechselt der Scanner, verliert der alte Raum das Signal.
Wie jedes Telefon-Signal zählt es in einem erreichbaren Raum wie Bewegung und versetzt die Person nie durch eine
Wand. Beim Start ist der Scanner-Raum nur „Telefon ist dort“ und kein Schritt, wie bei jedem Telefon-Knoten. Die
Person bleibt im Eintrag fest, der Tracker lässt sich nachträglich ändern.

#### Scenario: Neuladen, Telefon hängt am Scanner nebenan
- **WHEN** der Eintrag startet, der Küchen-Melder an ist und der Tracker den Scanner im Wohnzimmer nennt
- **THEN** ist der Raum die Küche
- Beleg: `tests/test_init.py::test_bluetooth_tracker_at_start_is_no_step`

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
Meldet der Kern einen hängenden Melder, nennt die Hülle ihn im Attribut `stuck_sensors`. Ist er länger als
`report_after` (Standard 3 h) an, gezählt ab dem Verlassen seines Raums, legt sie einen Reparatur-Hinweis je Melder an:
Batterie-Melder verlieren öfter ein Aus, und der Kern übergeht sie ohnehin. Der Hinweis verschwindet, wenn der Melder
ausgeht, nicht mehr erreichbar ist oder die Person seinen Raum betritt (Anwesenheit erklärt das An). Verlässt die
Person das Haus, bleibt er, solange der Melder an ist. Ohne Raum (weg oder noch unbekannt) meldet
der Kern nichts, weil dann ein Haustier oder Besuch der Grund sein kann.

#### Scenario: Radar bleibt nach dem Gehen an
- **WHEN** der Büro-Radar an bleibt, während die Person im Wohnzimmer ist, und später ausgeht
- **THEN** steht er nach 30 min in `stuck_sensors`, 3 h nach dem Verlassen des Büros gibt es den Hinweis `stuck_<eintrag>_<melder>`, nach
  dem Aus keinen mehr
- Beleg: `tests/test_init.py::test_stuck_sensor_issue`, `test_stuck_sensor_issue_stays_until_the_sensor_turns_off`,
  `tests/test_engine.py::test_report_counts_from_leaving_the_room`

### Requirement: Mediaplayer je Raum
Ein Raum SHALL Mediaplayer nennen können (Domain `media_player`), jeder gehört zu genau einem Raum. `playing`, `paused`
und `buffering` gehen als „läuft“ in den Kern, jeder andere Zustand als „gestoppt“, `unavailable` und `unknown` vergessen ihn. Beim
Start zählt ein Mediaplayer, der schon läuft, sofort.

#### Scenario: Pausiert beim Start, puffert, dann nicht verfügbar
- **WHEN** der Fernseher beim Start pausiert, die Person im Wohnzimmer ist, der Fernseher puffert und der Küchenmelder anschlägt, danach der
  Fernseher `unavailable` wird und der Küchenmelder erneut anschlägt
- **THEN** bleibt der Raum erst Wohnzimmer mit Kandidat Küche, danach ist er Küche
- Beleg: `tests/test_init.py::test_media_player_holds_the_room`

#### Scenario: Mediaplayer in zwei Räumen
- **WHEN** ein Raum einen Mediaplayer nennt, der schon bei einem anderen Raum steht
- **THEN** meldet der Dialog `used_in_other_room` am Feld Mediaplayer
- Beleg: `tests/test_config_flow.py::test_sensor_in_two_rooms_refused_and_area_rename_followed`
