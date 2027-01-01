# ha-room-trail — Verify-Kontrakt

Diese Datei sagt Prüf-Agents, was in diesem Repo gilt. Was hier nicht steht, wird nicht geraten.
Öffentliches Repo: keine echten Hosts, Namen, Entitäts-IDs aus dem Haus oder Zugänge, auch nicht in Tests und Commits.

## Prüfen

```bash
uv run -q --python 3.14 --no-project --with-requirements requirements_test.txt python -m pytest -q -p no:cacheprovider
```

- Stand 2027-01-01: 121 grün (51 Kern, 70 HA-Hülle mit `pytest-homeassistant` 2026.12.2). `requirements_test.txt` pinnt
  `habluetooth` auf den Stand von Home Assistant 2026.12.2, sonst scheitern alle Tests schon in den Fixtures.
- `hassfest` lokal (Beleg 2026-12-18: „Invalid integrations: 0“), Core-Skripte im Tag der Testversion, **ohne** den
  Ordner `homeassistant` der Core-Kopie (sonst verdeckt er das installierte Paket):

  ```bash
  git clone -q --depth 1 --branch 2026.12.2 --filter=blob:none --sparse https://github.com/home-assistant/core.git <tmp>/core
  git -C <tmp>/core sparse-checkout set --no-cone '/script/' '/packages/hassfest/'
  cd <tmp>/core && PYTHONPATH=packages/hassfest uv run -q --python 3.14 --no-project --with-requirements <repo>/requirements_test.txt \
    --with ruff --with tqdm python -m script.hassfest --integration-path <repo>/custom_components/room_trail
  ```

- GitHub Actions (`.github/workflows/validate.yml`): hassfest, HACS-Prüfung (gilt auch für den Marketplace), pytest.
- Nachrechnung (kein Pflichtlauf, braucht private Daten außerhalb des Repos):
  `python3 -I tools/replay.py <area_occupancy.db> <mapping.json>`. Beleg 2026-12-18: 92,3 % gleicher Raum,
  1,4 % anderer Hauptraum, 7 direkte Wechsel zwischen Haupträumen. Beleg 2026-12-23 (v0.1.5, Verlauf bis 15.11.): 95,5 % gleicher Raum,
  1,4 % anderer Hauptraum, 5 direkte Wechsel (v0.1.4 auf denselben Daten: 8). Beleg 2026-12-23 (v0.1.6): 95,4 %, 1,4 %,
  4 direkte Wechsel, 2546 statt 2767 Raumwechsel. Beleg 2027-01-01 (v0.1.8, 75 s): 95,4 %, 1,4 %, 4 direkte Wechsel. Die Nachrechnung verwirft Bewegungs-Intervalle über
  30 min ganz, die Engine erklärt einen Melder erst nach 30 min an, während die Person woanders ist, für hängend (`stuck_after`).

## Deploy (führt niemand automatisch aus)

- Version: `custom_components/room_trail/manifest.json` → `version`; vor jedem Ausrollen hochzählen. Der Release-Tag
  heißt `v<version>`.
- Weg: Tag und GitHub-Release, dann als eigenes Repository über den Marketplace installieren.
- Update einer installierten Version: Marketplace auf `v<version>` setzen, danach Home Assistant neu starten (neuer
  Python-Code lädt erst dann). Beleg: Die Integrationsinfo (`manifest/get` für `room_trail`) meldet dieselbe `version` wie
  `manifest.json`.
- Nach dem Einrichten mit Bluetooth-Tracker: Das Attribut `source` des Trackers muss als Verbindung `bluetooth` an einem
  der gewählten Scanner-Geräte stehen, sonst bekommt der Raum still kein Telefon-Signal.
- Remote `origin` = GitHub `martinhoess/ha-room-trail`. Ausgerollt: v0.1.8 (2027-01-01: `manifest/get` meldet 0.1.8 nach dem HA-Neustart um 22:46, Raum und `since` erhalten, Log und Reparaturen ohne Einträge; die neuen Regeln haben live noch nicht gegriffen); davor v0.1.7 (2026-12-27: Marketplace meldet v0.1.7 ohne offenen Neustart, nach dem HA-Neustart um 23:10; Log ohne Einträge der Integration. Neustart mit gespeichertem Raum am 2026-12-28 um 09:35: Raum und `since` erhalten, Grund `restored`, Belegt-Sensor nie aus); v0.1.0 kam über den Marketplace ohne Neustart, Updates brauchen einen.
