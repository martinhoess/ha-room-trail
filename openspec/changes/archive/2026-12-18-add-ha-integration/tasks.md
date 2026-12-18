## 1. Hülle

- [x] 1.1 Dialog Person und Raum-Untereinträge (`config_flow.py`, Übersetzungen de/en) — Beleg `tests/test_config_flow.py`
- [x] 1.2 Tracker: Zustände in den Kern, Takt, Reparatur-Hinweise (`tracker.py`) — Beleg `tests/test_init.py`
- [x] 1.3 Sensor „Raum“ und Belegt-Sensoren, Aufräumen entfernter Räume — Beleg `tests/test_init.py`, `tests/test_config_flow.py::test_removed_room_drops_its_sensor`
- [x] 1.5 Bluetooth-Tracker und Scanner je Raum — Beleg `test_bluetooth_scanner_is_a_phone_signal`, `test_reconfigure_adds_tracker_keeps_person`
- [x] 1.4 `hacs.json`, CI `validate.yml` — Beleg hassfest lokal „Invalid integrations: 0“

## 2. Offen

- [ ] 2.1 Geistermelder, der beim Heimkommen an ist, setzt den ersten Raum (bekannt, kein Test im Haus)
