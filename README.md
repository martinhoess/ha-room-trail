# Room Trail

Room Trail ist eine Integration für Home Assistant, die bestimmt, in welchem Raum sich eine Person aufhält.
Sie ist für Haushalte gebaut, in denen fast immer nur eine Person zuhause ist.

Die Grundlage sind Bewegungsmelder, Türkontakte und ein Wegegraph, der festhält, welche Räume aneinander
grenzen. Man kommt nur über Nachbarräume von einem Raum in einen anderen. Meldet ein Raum Bewegung, der auf
diesem Weg nicht erreichbar ist, gilt das zunächst als Fehlauslöser. Signale wie „Telefon in der Nähe“ wirken
wie Bewegung, aber nie durch eine Wand, und helfen, wenn ein Melder versagt hat. Gelernt wird nichts, jede Entscheidung hat eine Regel und einen Grund.

## Einrichten

Installation als eigenes Repository über den Marketplace (Kategorie Integration), danach unter Geräte & Dienste
„Room Trail“ hinzufügen:

1. Person wählen. Ein Eintrag gehört zu einer Person. Optional dazu ein Bluetooth-Tracker des Telefons, etwa von
   Private BLE Device; er lässt sich auch später über „Neu konfigurieren“ eintragen.
2. Je Raum einen Untereintrag anlegen: Bereich, Nachbarräume, Bewegungs- oder Präsenzmelder, Türkontakte und
   Telefon-Knoten (Binärsensoren, die an sind, wenn das Telefon in der Nähe ist). Steht im Raum nur ein
   Bluetooth-Proxy, kommt er unter „Bluetooth-Scanner“ dazu: Hört dieser Scanner das Telefon am besten, zählt das
   als Telefon-Signal des Raums. Nachbarn muss man nur auf einer
   Seite eintragen, der Graph gilt in beide Richtungen. Optional kommen Mediaplayer dazu, etwa der Fernseher, und unter
   „Bedienung von Hand“ Sensoren, die angehen, wenn jemand etwas im Raum benutzt, etwa den Rechner. Als Nachbar zählt nur ein Bereich, der selbst ein Raum ist, und
   jeder Melder gehört zu genau einem Raum (eine Tür zwischen Flur und Wohnzimmer also zu einem von beiden).

Danach gibt es einen Sensor „Raum“ mit dem Bereich als Zustand (`not_home`, wenn die Person weg ist) und den
Attributen `reason`, `via`, `candidate`, `since` und `stuck_sensors`, dazu je Raum einen Belegt-Sensor. Ein Melder, der
länger als 3 Stunden hängt, erscheint zusätzlich unter Reparaturen. Kurze Aufenthalte kommen vor (Durchgehen), Automationen brauchen
deshalb ein `for:`.

## Regeln

- **Betreten:** Bewegung oder Türwechsel in einem Nachbarraum übernimmt den Raum sofort. Ein entfernter Raum
  zählt, wenn die Räume dazwischen seit dem Betreten des aktuellen Raums und in den letzten 120 s Bewegung hatten
  oder ihr Melder noch an ist. Ausnahme: Ein Raum, den man vor weniger als 75 s verlassen hat, zählt
  nicht über einen Melder, der nur noch vom Hinweg an ist, und das Schließen seiner Tür zählt in dieser Zeit nicht. So holt weder ein
  nachlaufender Radar noch die Tür, die man hinter sich zuzieht, jemanden zurück.
- **Hängende Melder:** Ein Melder, der länger als 30 min an ist, während die Person woanders ist, gilt als hängend (gezählt ab dem Verlassen seines Raums).
  Er hält seinen Raum nicht mehr belegt und steht im Attribut `stuck_sensors`; 3 Stunden nach dem Verlassen des Raums kommt ein Hinweis unter Reparaturen,
  bis der Melder ausgeht oder die Person den Raum wieder betritt. Im eigenen Raum ist langes An Anwesenheit (Radar beim Sitzen). Ist die Person weg, wird nichts Neues
  gemeldet (Haustier, Besuch).
- **Kandidat:** Bewegung in einem nicht erreichbaren Raum wird zum Kandidaten. Er gilt erst, wenn binnen 180 s ein
  zweiter, unabhängiger Hinweis kommt: ein anderer Melder dort, Bewegung nebenan oder das Telefon-Signal des
  Raums. Der aktuelle Raum muss dabei still sein, und sein Telefon-Signal muss aus sein. Derselbe Melder zweimal
  zählt nicht, denn genau so flattern Radarmelder.
- **Telefon:** Ein Telefon-Signal in einem erreichbaren Raum wirkt wie Bewegung. Ist der aktuelle Raum 60 s still
  und meldet ein Nachbarraum das Telefon, kehrt Room Trail dorthin zurück (gegen Übersprechen von Meldern). Melden mehrere Nachbarn das Telefon, gewinnt der, in dem es zuletzt anging.
- **Medien:** Spielt, puffert oder pausiert ein Mediaplayer im Raum der Person, verlässt sie ihn nur über einen bestätigten
  Kandidaten oder eine Bedienung von Hand anderswo. Ein einzelner Melder nebenan, der bis zur Couch sieht, versetzt sie dann nicht.
  Dass etwas läuft, setzt nie einen Raum.
- **Bedienung von Hand:** Benutzt jemand den Rechner oder spielt nach einer Pause weiter, gilt dieser Raum sofort, auch ohne Weg und
  auch wenn Melder im aktuellen Raum noch auslösen (etwa durch einen Heizlüfter). Bedingung ist ein zweiter Beleg im selben
  Moment: ein Melder oder das Telefon-Signal in diesem Raum. Ein Rechner, der von selbst aufwacht, versetzt niemanden, solange dort keins von beiden an ist.
- **Abwesend:** Ist die Person seit 120 s nicht zuhause, gibt es keinen Raum. Nach dem Heimkommen zählt die erste
  Bewegung ohne Wegeprüfung.
- **Neustart:** Nach einem Neustart von Home Assistant oder einem Neuladen gilt der Raum von vorher weiter (Grund `restored`).
  Erst wenn Home Assistant läuft und die Geräte dieses Raums wieder da sind (höchstens 60 s später), entscheidet Room Trail: Spricht
  dort etwas für die Person (Melder, Telefon-Signal, laufender Mediaplayer), zählt Bewegung seit dem Neustart nach den normalen Regeln.
  Sonst gilt der Raum mit der letzten Bewegung, denn sie kann inzwischen gegangen sein. Gab es keine, zählt noch 180 s lang Bewegung in jedem anderen
  Raum ohne Wegeprüfung. Ein Melder, der schon vor dem Neustart an war, zählt dabei nicht.

## Nachrechnen

`tools/replay.py` lässt den Kern über einen aufgezeichneten Verlauf laufen. Er liest die Intervall-Tabelle einer
Datenbank von Area Occupancy Detection und eine JSON-Zuordnung von Entitäten zu Räumen (Aufbau im Kopf der Datei).

Ergebnis an einem echten Verlauf über 28 Tage (ein Haushalt, 8 Räume, 9 Melder, 1 Türkontakt, 1 Telefon-Knoten),
verglichen mit den Phasen, in denen ein BLE-Raumsensor mindestens 10 min denselben Raum meldete:

| | Anteil |
|---|---|
| gleicher Raum | 95,4 % |
| Durchgangs- oder Nebenraum | 3,2 % |
| anderer Hauptraum | 1,4 % |

Direkte Wechsel zwischen zwei Haupträumen ohne Zwischenraum: 4 in 28 Tagen. Der BLE-Sensor selbst sprang im selben
Zeitraum über 1800-mal kurz durch eine Wand.

## Tests

```bash
uv run -q --python 3.14 --no-project --with-requirements requirements_test.txt python -m pytest -q -p no:cacheprovider
```

## Lizenz

WTFPL, siehe `LICENSE`.
