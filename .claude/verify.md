# ha-room-trail — Verify-Kontrakt

Diese Datei sagt Prüf-Agents, was in diesem Repo gilt. Was hier nicht steht, wird nicht geraten.
Öffentliches Repo: keine echten Hosts, Namen, Entitäts-IDs aus dem Haus oder Zugänge, auch nicht in Tests und Commits.

## Prüfen

```bash
uv run -q --python 3.14 --no-project --with pytest python -m pytest -q -p no:cacheprovider -c /dev/null --rootdir . tests
```

- Stand 2026-12-18: 25 grün. Nur der Kern `engine.py`, ohne Home Assistant; `pytest.ini` und `requirements_test.txt`
  gelten erst für die HA-Hülle (noch nicht gebaut).
- Nachrechnung (kein Pflichtlauf, braucht private Daten außerhalb des Repos):
  `python3 -I tools/replay.py <area_occupancy.db> <mapping.json>`. Beleg 2026-12-18: 92,3 % gleicher Raum,
  1,4 % anderer Hauptraum, 7 direkte Wechsel zwischen Haupträumen. Die Nachrechnung verwirft Bewegungs-Intervalle über
  30 min ganz, die Engine lässt einen Melder nach 30 min nur nicht mehr als belegt gelten (`stuck_after`).

## Deploy

Noch keiner. Die HA-Hülle folgt als eigene OpenSpec-Änderung.
