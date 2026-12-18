# ha-room-trail — Verify-Kontrakt

Diese Datei sagt Prüf-Agents, was in diesem Repo gilt. Was hier nicht steht, wird nicht geraten.
Öffentliches Repo: keine echten Hosts, Namen, Entitäts-IDs aus dem Haus oder Zugänge, auch nicht in Tests und Commits.

## Prüfen

```bash
uv run -q --python 3.14 --no-project --with pytest python -m pytest -q -p no:cacheprovider -c /dev/null --rootdir . tests
```

- Stand 2026-12-18: 23 grün. Nur der Kern `engine.py`, ohne Home Assistant; `pytest.ini` und `requirements_test.txt`
  gelten erst für die HA-Hülle (noch nicht gebaut).
- Nachrechnung (kein Pflichtlauf, braucht private Daten außerhalb des Repos):
  `python3 -I tools/replay.py <area_occupancy.db> <mapping.json>`. Beleg 2026-12-18: 92,4 % gleicher Raum,
  1,3 % anderer Hauptraum, 3 direkte Wechsel zwischen Haupträumen. Die Nachrechnung verwirft Bewegungs-Intervalle über
  30 min als hängend; die Engine selbst kennt diese Regel noch nicht (offen für die HA-Hülle).

## Deploy

Noch keiner. Die HA-Hülle folgt als eigene OpenSpec-Änderung.
