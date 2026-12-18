## Warum

Der Kern entscheidet den Raum, aber Home Assistant sieht davon noch nichts. Die Hülle verbindet den Kern mit echten
Zuständen und macht das Ergebnis als Entitäten nutzbar.

## Was sich ändert

- Einrichtung im Dialog: ein Eintrag je Person, je Raum ein Untereintrag mit Bereich, Nachbarn, Meldern, Türen und
  Telefon-Knoten.
- Ein Sensor „Raum“ je Person, je Raum ein Belegt-Sensor.
- Hängende Melder erscheinen als Reparatur-Hinweis.
- Optional ein Bluetooth-Tracker des Telefons (etwa Private BLE Device): Der Scanner, der das Telefon am besten
  hört, gibt seinem Raum das Telefon-Signal. So bekommen Räume ein Telefon-Signal, in denen nur ein
  Bluetooth-Proxy steht.
- Auslieferung über den Marketplace (HACS-Format), Prüfung per hassfest, HACS-Action und pytest.

## Nicht enthalten

- Mehrere Personen, die sich gegenseitig beeinflussen. Jede Person rechnet für sich.
- Eigene Auswertung von Bluetooth-Signalstärken. Room Trail nimmt den Scanner, den Home Assistant als nächsten nennt.
