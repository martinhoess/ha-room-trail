# Laufender Fernseher hält den Raum

## Why

Ein Wohnzimmer ohne eigenen Melder grenzt an eine Küche, deren Bewegungsmelder bis zur Couch sieht. Wer vor dem
Fernseher sitzt und sich bewegt, landet in der Küche, nach 60 s holt ihn das Telefon-Signal zurück. Licht und
Wandtablet folgen diesem Sprung. Ein laufender oder pausierter Fernseher ist ein guter Hinweis, dass jemand
sitzen bleibt.

## What Changes

- Je Raum optional Mediaplayer. Spielt oder pausiert einer im Raum der Person, verlässt sie ihn nur über einen
  bestätigten Kandidaten, nicht über einen Weg, ein Telefon-Signal oder die Rückkehr zum Telefon.
- Ein Mediaplayer ist keine Aktivität und setzt nie selbst einen Raum. In anderen Räumen wirkt er nicht.
- `unavailable` und `unknown` zählen wie gestoppt.

## Capabilities

### Modified Capabilities

- `room-tracking`: neue Anforderung „Laufende Medien halten den Raum“
- `ha-integration`: Feld „Mediaplayer“ im Raum-Dialog

## Impact

Version 0.1.2. Ohne eingetragene Mediaplayer ändert sich nichts.
