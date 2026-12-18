# Room Trail

Room Trail ist eine Integration für Home Assistant, die bestimmt, in welchem Raum sich eine Person aufhält.
Sie ist für Haushalte gebaut, in denen fast immer nur eine Person zuhause ist.

Die Grundlage sind Bewegungsmelder, Türkontakte und ein Wegegraph, der festhält, welche Räume aneinander
grenzen. Man kommt nur über Nachbarräume von einem Raum in einen anderen. Meldet ein Raum Bewegung, der auf
diesem Weg nicht erreichbar ist, gilt das zunächst als Fehlauslöser. Signale wie „Telefon in der Nähe“ bestätigen
nur und helfen, wenn ein Melder versagt hat. Gelernt wird nichts, jede Entscheidung hat eine Regel und einen Grund.

Stand: Der Kern (`custom_components/room_trail/engine.py`) ist fertig und getestet. Der Dialog und die Sensoren
für Home Assistant fehlen noch.

## Regeln

- **Betreten:** Bewegung oder Türwechsel in einem Nachbarraum übernimmt den Raum sofort. Ein entfernter Raum
  zählt, wenn die Räume dazwischen seit dem Betreten des aktuellen Raums und in den letzten 120 s Bewegung hatten
  oder ihr Melder noch an ist. Ausnahme: In den ersten 45 s nach einem Wechsel zählt der Raum, aus dem man kam,
  nicht über einen Melder, der nur noch vom Hinweg an ist. So holt ein nachlaufender Radar niemanden zurück.
- **Hängende Melder:** Ein Melder, der länger als 30 min an ist, während die Person woanders ist, gilt als hängend.
  Er hält seinen Raum nicht mehr belegt und wird gemeldet. Im eigenen Raum ist langes An Anwesenheit (Radar beim Sitzen).
- **Kandidat:** Bewegung in einem nicht erreichbaren Raum wird zum Kandidaten. Er gilt erst, wenn binnen 180 s ein
  zweiter, unabhängiger Hinweis kommt: ein anderer Melder dort, Bewegung nebenan oder das Telefon-Signal des
  Raums. Der aktuelle Raum muss dabei still sein, und sein Telefon-Signal muss aus sein. Derselbe Melder zweimal
  zählt nicht, denn genau so flattern Radarmelder.
- **Telefon:** Ein Telefon-Signal in einem erreichbaren Raum wirkt wie Bewegung. Ist der aktuelle Raum 60 s still
  und meldet genau ein Nachbarraum das Telefon, kehrt Room Trail dorthin zurück (gegen Übersprechen von Meldern).
- **Abwesend:** Ist die Person seit 120 s nicht zuhause, gibt es keinen Raum. Nach dem Heimkommen zählt die erste
  Bewegung ohne Wegeprüfung.

## Nachrechnen

`tools/replay.py` lässt den Kern über einen aufgezeichneten Verlauf laufen. Er liest die Intervall-Tabelle einer
Datenbank von Area Occupancy Detection und eine JSON-Zuordnung von Entitäten zu Räumen (Aufbau im Kopf der Datei).

Ergebnis an einem echten Verlauf über 28 Tage (ein Haushalt, 8 Räume, 9 Melder, 1 Türkontakt, 1 Telefon-Knoten),
verglichen mit den Phasen, in denen ein BLE-Raumsensor mindestens 10 min denselben Raum meldete:

| | Anteil |
|---|---|
| gleicher Raum | 92,3 % |
| Durchgangs- oder Nebenraum | 6,3 % |
| anderer Hauptraum | 1,4 % |

Direkte Wechsel zwischen zwei Haupträumen ohne Zwischenraum: 7 in 28 Tagen, fast alle über einen noch belegten Flur. Der BLE-Sensor selbst sprang im selben
Zeitraum über 1800-mal kurz durch eine Wand.

## Tests

```bash
uv run -q --python 3.14 --no-project --with pytest python -m pytest -q -p no:cacheprovider -c /dev/null --rootdir . tests
```

## Lizenz

WTFPL, siehe `LICENSE`.
