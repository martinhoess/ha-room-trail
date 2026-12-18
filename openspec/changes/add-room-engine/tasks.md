## 1. Kern

- [x] 1.1 `custom_components/room_trail/engine.py` mit Graph, Wegeprüfung, Kandidat, Telefon-Rückkehr, Abwesenheit (Beleg: `tests/test_engine.py`)
- [x] 1.2 Tests zu jedem Szenario der Spec (Beleg: pytest grün)

## 2. Nachrechnung

- [x] 2.1 `tools/replay.py` liest Intervalle aus einer Area-Occupancy-Datenbank (Beleg: Lauf über 18.10.–15.11.)
- [x] 2.2 Kennzahlen im README festhalten (Beleg: README)

## 3. Abschluss

- [x] 3.1 Review (ash), Findings beheben, Commit (Beleg: Review-Ergebnis)
- [x] 3.2 `.claude/verify.md` anlegen (Beleg: mother grün)

## Offen für die HA-Hülle

- Hängende Melder (länger als 30 min an) halten den aktuellen Raum belegt; die Nachrechnung verwirft sie, die Engine noch nicht.
- Ein Geister-Melder, der während der Abwesenheit angeht und beim Heimkommen noch an ist, setzt den ersten Raum.
