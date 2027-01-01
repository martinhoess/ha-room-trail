# ha-integration Specification

## Purpose

Die Hülle bringt den Kern nach Home Assistant: Einrichtung je Person und Raum im Dialog, Zustände der Melder in den
Kern, ein Sensor „Raum“ und je Raum ein Belegt-Sensor, dazu Reparatur-Hinweise für hängende und fehlende Melder.

## Requirements

### Requirement: Einrichtung je Person und Raum
Ein Eintrag gehört zu genau einer Person. Jeder Raum ist ein Untereintrag mit einem Bereich, der in diesem Eintrag nur
einmal vorkommt. Ein Raum kann sich nicht selbst als Nachbarn haben. Jede Entität gehört zu genau einem Raum und hat
dort genau eine Rolle (Melder, Tür, Telefon, Mediaplayer oder Bedienung von Hand); der Dialog prüft das über alle Felder. Ein neuer
Belegt-Sensor bekommt die ID `binary_sensor.<person>_room_<bereichs-id>`, damit alle Räume einen gemeinsamen Präfix
haben; bestehende Sensoren behalten ihre ID. Ändern sich die Räume, lädt der Eintrag neu und behält den Raum, solange es
ihn noch gibt (siehe „Raum über einen Neustart“).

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
nur als „an“ und ist kein Schritt. Ausnahme: Gibt es noch keinen Raum, auch keinen wiederhergestellten, setzt er den ersten. Beim Start setzt ihn der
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

### Requirement: Raum über einen Neustart
Nach einem Neustart von Home Assistant und nach einem Neuladen SHALL der Raum von vorher gelten, mit Grund `restored` und dem
alten `since`, egal wie lange die Pause war. Gespeichert wird er über den Wiederherstellungs-Speicher von Home Assistant, ohne eigene
Datei. Während Home Assistant herunterfährt, ändert sich der Raum nicht mehr. War der letzte Zustand `not_home` und die Person
ist zuhause, bleibt es wie nach jedem Heimkommen bei `not_home` bis zum ersten Hinweis. Ist die Person beim Start abwesend,
gilt `not_home`. `unknown` gibt es nur, wenn nie ein Raum bekannt war oder es den gespeicherten nicht mehr gibt.

Solange Home Assistant hochfährt, SHALL sich der Raum nicht ändern, außer die Person ist weg; Melder, Türen, Telefon und Mediaplayer
werden nur notiert. Entschieden wird einmal, sobald Home Assistant läuft und die Person und alle Entitäten des alten Raums wieder
verfügbar sind, spätestens 60 s nach dem Start:

- Spricht im alten Raum etwas für die Person (Melder an, Telefon-Signal, laufender Mediaplayer), zählen die notierten echten Wechsel
  der Reihe nach mit den normalen Regeln. Ein Weg führt so weiter, ein einzelner Fehlauslöser weit weg wird nur Kandidat.
- Spricht dort nichts, gilt ohne Wegeprüfung der Raum mit der letzten Bewegung, denn der Weg kann Lücken haben. Hier zählt auch ein
  Melder, der sich nur mit `on` zurückmeldet, außer er war schon vor dem Neustart an. Das Zuziehen der Tür hinter
  sich zählt wie sonst nicht, ebenso wenig ein Melder, der binnen 75 s nach dem Verlassen seines Raums noch einmal anschlägt, außer nebenan.
- Gab es gar keine Bewegung, bleibt der alte Raum. Spricht dort auch nichts, zählt noch 180 s lang Bewegung in einem anderen
  Raum ohne Wegeprüfung, bis sich im alten Raum etwas rührt.
- War die Person vorher weg und ist jetzt zuhause, gilt der Raum der letzten Bewegung, sonst der des zuletzt eingeschalteten Melders,
  der nicht schon vor dem Neustart an war.

Danach gelten die normalen Regeln; die 60 s bis zur Rückkehr zum Telefon beginnen mit der Entscheidung. Die Liste der vorher
eingeschalteten Melder übersteht eine Umbenennung und einen zweiten Neustart, solange sich der Melder nicht zurückgemeldet hat.

Bekannte Grenzen: Nach einem Absturz ist der gespeicherte Raum bis zu 15 min alt. Geht die Person, bevor die Melder wieder da sind, und
läuft im alten Raum ein Mediaplayer, bleibt der alte Raum, bis ein Kandidat bestätigt ist. Spricht im alten Raum nichts für die Person,
holt ein Fehlauslöser anderswo sie bis 180 s nach der Entscheidung dorthin. Ist ein Melder des alten Raums dauerhaft nicht
verfügbar, fällt die Entscheidung erst nach den 60 s. Wird vor der Entscheidung neu geladen oder noch einmal neu gestartet, geht die
Bewegung bis dahin verloren. Ein Flur-Melder, der bei der Entscheidung schon wieder aus ist, kann als Brücke fehlen. Wechsel des
Telefon-Signals vor der Entscheidung werden nicht nachgespielt, das holt die Rückkehr zum Telefon nach.

#### Scenario: Neustart, während die Person still in einem Raum ohne Melder sitzt
- **WHEN** der Raum vorher Wohnzimmer war und nach dem Start kein Melder an ist
- **THEN** zeigt der Sensor „Raum“ von Anfang an das Wohnzimmer, der Belegt-Sensor war nie aus, und der nächste Weg zählt normal
- Beleg: `tests/test_init.py::test_room_survives_a_restart`, `test_room_survives_a_reload`

#### Scenario: Fremder Melder ist nach dem Neustart an
- **WHEN** der Büro-Radar während oder nach dem Hochfahren angeht, und im Wohnzimmer das Telefon gehört wird oder der Fernseher läuft oder
  pausiert, auch wenn sich beide erst nach dem Radar oder kurz nach dem Start melden; oder der Radar schon vor dem Neustart an war
- **THEN** bleibt der Raum Wohnzimmer
- Beleg: `tests/test_init.py::test_restart_with_a_sensor_on_elsewhere`, `test_restart_tv_holds_the_room`,
  `test_sensor_next_door_back_on_is_no_step`, `test_edge_during_startup_waits_for_the_room`, `test_room_waits_for_its_devices_to_connect`,
  `test_sensor_on_since_before_the_restart_is_no_news`, `test_renamed_sensor_that_is_on_is_no_news`,
  `test_second_restart_keeps_the_sensors_not_back_yet`

#### Scenario: Während des Neustarts gegangen
- **WHEN** im Wohnzimmer nichts für die Person spricht und anderswo während des Hochfahrens Bewegung war, der Büro-Radar neu an ist oder
  binnen 180 s angeht; oder erst danach
- **THEN** ist der Raum der mit der letzten Bewegung, auch wenn die Wohnzimmertür danach zuging; im letzten Fall ist das Büro nur Kandidat
- Beleg: `tests/test_init.py::test_walked_during_the_restart`, `test_edge_during_startup_counts_if_nothing_speaks_for_the_room`,
  `test_room_waits_a_minute_at_most`, `test_first_edge_after_a_restart_needs_no_path`, `test_sensor_late_after_a_restart`,
  `test_late_edge_after_a_restart_is_only_a_candidate`, `test_door_shut_behind_during_startup`,
  `test_door_shut_behind_with_the_phone_still_heard`

#### Scenario: Gegangen, während im alten Raum noch etwas an ist
- **WHEN** während des Hochfahrens der Flur und danach ein Raum dahinter anschlägt, und im alten Raum der Radar nachläuft oder der
  Fernseher pausiert
- **THEN** ist der Raum der hinter dem Flur
- Beleg: `tests/test_init.py::test_walk_during_startup_past_a_radar_still_on`, `test_walk_during_startup_past_a_paused_tv`

#### Scenario: Radar schlägt hinter der Person noch einmal an, Flur meldet zuletzt
- **WHEN** die Person während des Hochfahrens vom Büro ins Wohnzimmer geht und der Büro-Radar 15 s später kurz anschlägt; oder bei
  eingeschaltetem Büro-Radar erst Wohnzimmertür und Küche und dann der Flur anschlagen
- **THEN** ist der Raum das Wohnzimmer; im zweiten Fall der Flur, denn als die Küche anschlug, gab es noch keinen Weg dorthin
- Beleg: `tests/test_init.py::test_radar_echo_during_startup`, `test_notes_do_not_see_later_steps`

#### Scenario: Telefon nebenan, Bewegung im alten Raum
- **WHEN** die Küche wiederhergestellt ist und das Telefon-Signal des Wohnzimmers beim langen Hochfahren oder kurz danach auftaucht; oder
  der Küchen-Melder nach dem Neustart an- und ausgeht und dann der Büro-Radar anschlägt
- **THEN** bleibt der Raum Küche, im ersten Fall bis 60 s nach der Entscheidung (dann gilt die Rückkehr zum Telefon), im zweiten mit dem Büro als Kandidat
- Beleg: `tests/test_init.py::test_long_startup_does_not_follow_the_phone`, `test_phone_node_back_after_a_restart_is_no_step`,
  `test_motion_in_the_restored_room_proves_it`

#### Scenario: Gegangen oder heimgekommen, Raum entfernt
- **WHEN** die Person beim Start abwesend ist; oder vorher `not_home` war und jetzt zuhause ist, auch wenn ihre Entität erst spät auftaucht
  und ein Melder hängt; oder es den Raum nicht mehr gibt
- **THEN** zeigt der Sensor `not_home`, ebenso im zweiten Fall bis zur ersten Bewegung; im dritten `unknown`
- Beleg: `tests/test_init.py::test_away_after_a_restart`, `test_home_during_the_restart`, `test_was_away_and_the_person_loads_late`,
  `test_home_during_the_restart_with_a_hanging_sensor`, `test_home_during_startup_after_the_sensor` (der Melder ging neu an: sein Raum gilt), `test_removed_room_is_not_restored`

#### Scenario: Herunterfahren
- **WHEN** Home Assistant stoppt und Melder nacheinander `unavailable` werden oder eine Tür wechselt
- **THEN** bleiben der gespeicherte Raum und die Liste der eingeschalteten Melder die von vorher
- Beleg: `tests/test_init.py::test_shutdown_keeps_the_room_to_restore`

### Requirement: Umbenannte und fehlende Entitäten
Bekommt eine beobachtete Entität (Melder, Tür, Telefon-Knoten, Mediaplayer, Bedienung von Hand, Person, Bluetooth-Tracker) eine neue ID,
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
Wand. Beim Start, und wenn der Tracker das Telefon erst später zum ersten Mal hört, ist der Scanner-Raum nur „Telefon ist dort“ und kein Schritt, wie bei jedem Telefon-Knoten. Die
Person bleibt im Eintrag fest, der Tracker lässt sich nachträglich ändern.

#### Scenario: Neuladen, Telefon hängt am Scanner nebenan
- **WHEN** der Eintrag startet, der Küchen-Melder an ist und der Tracker den Scanner im Wohnzimmer nennt
- **THEN** ist der Raum die Küche
- Beleg: `tests/test_init.py::test_bluetooth_tracker_at_start_is_no_step`, `test_bluetooth_tracker_turning_up_late_is_no_step`,
  `test_bluetooth_tracker_hears_the_phone_late`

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

### Requirement: Bedienung von Hand je Raum
Ein Raum SHALL Entitäten nennen können, die angehen, wenn dort jemand etwas benutzt (Domains `binary_sensor`, `sensor`,
`input_boolean`). Nur der Wechsel von `off` auf `on` zählt als Bedienung, Groß- und Kleinschreibung ist egal; `on` beim Start oder nach
`unavailable` zählt nicht, und Ausgehen sagt nichts über das Verlassen. Als zweiter Beleg für sich selbst zählt
eine solche Entität nicht, und nach einem Neustart wartet Room Trail nicht auf sie (ein ausgeschalteter Rechner bleibt `unavailable`). Bei einem Mediaplayer des Raums SHALL der Wechsel von `paused`
auf `playing` oder `buffering` ebenso zählen. Anderes Abspielen zählt nicht, denn die nächste Folge startet von selbst, und der
Fernseher läuft weiter, wenn die Person kurz hinausgeht. Bekannte Grenze: Ein Player, der beim Wechsel zum nächsten Video von
selbst kurz `paused` meldet, sieht wie Weiterspielen aus; er gehört nicht in das Feld. Was eine Bedienung bewirkt, steht in der Spec `room-tracking`.

#### Scenario: Rechner benutzt
- **WHEN** die Küche belegt ist, der Büro-Radar angeht und der Rechner im Büro von `OFF` auf `ON` wechselt
- **THEN** ist der Raum Büro mit Grund `action`; `ON` nach `unavailable` und ein späteres `OFF` ändern nichts
- Beleg: `tests/test_init.py::test_action_sensor_sets_the_room`, `test_action_sensor_on_at_start_sets_no_first_room`,
  `test_restart_does_not_wait_for_an_action_sensor`

#### Scenario: Weiterspielen nach einer Pause
- **WHEN** der Raum Büro ist, das Telefon-Signal im Wohnzimmer an ist und der Fernseher dort von `paused` auf `playing` oder `buffering` wechselt
- **THEN** ist der Raum Wohnzimmer; `idle` auf `playing` oder Weiterspielen ohne Telefon-Signal ändert nichts
- Beleg: `tests/test_init.py::test_resuming_a_player_sets_the_room`, `test_resuming_through_buffering_sets_the_room`

#### Scenario: Entität in zwei Räumen
- **WHEN** ein Raum bei der Bedienung eine Entität nennt, die schon bei einem anderen Raum steht
- **THEN** meldet der Dialog `used_in_other_room` am Feld
- Beleg: `tests/test_config_flow.py::test_sensor_in_two_rooms_refused_and_area_rename_followed`
