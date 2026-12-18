# Raum einer Person aus Bewegung und Wegen

## Why

Die bisherige Lösung (Area Occupancy mit eigenem Fork, Bermuda) war zugleich zu träge und zu unsicher. Bermuda
sprang durch Wände: Vom 18.10. bis 15.11. gab es 1826 Sprünge Büro ↔ Schlafzimmer unter 60 s, und jedes Mittel
dagegen kostete Reaktionszeit. Die Belegung beruhte auf gelernten Werten, die sich nur schwer nachvollziehen ließen.

In einem Haus mit einer Person gibt es aber eine harte Regel: Man kommt nur über Nachbarräume von einem Raum in
einen anderen. Echte Raumwechsel liefen in den alten Daten zu 91 % über einen Durchgangsmelder.

## What Changes

- Neuer Kern `engine.py` ohne Home-Assistant-Abhängigkeit: Er nimmt Ereignisse (Bewegung, Tür, Telefon in der
  Nähe, Person zuhause) entgegen und führt den aktuellen Raum samt Grund.
- Nachrechnung gegen die gespeicherten Verläufe von 2026-10-18 bis 2026-11-15 (`tools/replay.py`).
- Die Home-Assistant-Hülle (Dialog, Sensoren) folgt als eigene Änderung.

## Capabilities

### New Capabilities

- `room-tracking`: Raum einer Person aus Ereignissen und Wegegraph

## Impact

Neues Repo. Auf dem Test-HA ändert diese Änderung nichts.
