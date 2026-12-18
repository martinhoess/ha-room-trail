## ADDED Requirements

### Requirement: Mediaplayer je Raum
Ein Raum SHALL Mediaplayer nennen können (Domain `media_player`), jeder gehört zu genau einem Raum. `playing` und `paused`
gehen als „läuft“ in den Kern, jeder andere Zustand als „gestoppt“, `unavailable` und `unknown` vergessen ihn. Beim
Start zählt ein Mediaplayer, der schon läuft, sofort.

#### Scenario: Pausiert beim Start, dann nicht verfügbar
- **WHEN** der Fernseher beim Start pausiert, die Person im Wohnzimmer ist und der Küchenmelder anschlägt, danach der
  Fernseher `unavailable` wird und der Küchenmelder erneut anschlägt
- **THEN** bleibt der Raum erst Wohnzimmer mit Kandidat Küche, danach ist er Küche
- Beleg: `tests/test_init.py::test_media_player_holds_the_room`

#### Scenario: Mediaplayer in zwei Räumen
- **WHEN** ein Raum einen Mediaplayer nennt, der schon bei einem anderen Raum steht
- **THEN** meldet der Dialog `used_in_other_room` am Feld Mediaplayer
- Beleg: `tests/test_config_flow.py::test_sensor_in_two_rooms_refused_and_area_rename_followed`
