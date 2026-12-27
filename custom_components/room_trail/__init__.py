"""Room Trail: which room a person is in, from motion, doors and the way rooms connect."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import restore_state
from homeassistant.helpers.event import async_track_entity_registry_updated_event

from .const import ATTR_ON, CONF_AREA, CONF_PERSON, CONF_PHONE_TRACKER, DOMAIN, ENTITY_KEYS, SUBENTRY_ROOM
from .tracker import RoomTracker

PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR]

type RoomTrailConfigEntry = ConfigEntry[RoomTracker]


async def async_setup_entry(hass: HomeAssistant, entry: RoomTrailConfigEntry) -> bool:
    """Build the tracker from the rooms (subentries) and start following states."""
    rooms = [dict(sub.data) for sub in entry.subentries.values() if sub.subentry_type == SUBENTRY_ROOM]
    tracker = RoomTracker(hass, entry.entry_id, entry.data[CONF_PERSON], rooms, entry.data.get(CONF_PHONE_TRACKER))
    entry.runtime_data = tracker
    _remove_old_rooms(hass, entry, rooms)
    _restore(hass, entry, tracker)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(tracker.start())

    @callback
    def renamed(event: Event[er.EventEntityRegistryUpdatedData]) -> None:
        """A watched entity got a new id: the entry follows (the update listener reloads), or its room falls silent."""
        old, new = event.data.get("old_entity_id"), event.data["entity_id"]
        if event.data["action"] == "remove":
            tracker.report_missing()  # its state may be gone already, then nothing else would notice
        if old is None:
            return
        tracker.renamed(old, new)
        if old in entry.data.values():
            data = {k: new if v == old else v for k, v in entry.data.items()}
            unique_id = new if entry.unique_id == old else entry.unique_id
            hass.config_entries.async_update_entry(entry, data=data, unique_id=unique_id)
        for sub in list(entry.subentries.values()):
            data = {k: [new if e == old else e for e in v] if k in ENTITY_KEYS else v for k, v in sub.data.items()}
            if data != dict(sub.data):
                hass.config_entries.async_update_subentry(entry, sub, data=data)

    entry.async_on_unload(async_track_entity_registry_updated_event(hass, tracker.watched, renamed))
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: RoomTrailConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_reload(hass: HomeAssistant, entry: RoomTrailConfigEntry) -> None:
    """Rooms added, changed or removed: rebuild the graph (the engine starts fresh, with the room from before)."""
    await hass.config_entries.async_reload(entry.entry_id)


def _restore(hass: HomeAssistant, entry: RoomTrailConfigEntry, tracker: RoomTracker) -> None:
    """Hand the last state of the room sensor to the tracker. Not in the sensor itself: the occupancy sensors would
    start as off and turn on a moment later, which looks like somebody entering."""
    entity_id = er.async_get(hass).async_get_entity_id(Platform.SENSOR, DOMAIN, f"{entry.entry_id}_room")
    last = restore_state.async_get(hass).async_get_stored_state(entity_id) if entity_id else None
    if last is not None:
        extra = last.extra_data.as_dict() if last.extra_data else {}
        tracker.restore(last.state, extra.get(ATTR_ON, []))


def _remove_old_rooms(hass: HomeAssistant, entry: RoomTrailConfigEntry, rooms: list[dict]) -> None:
    """A removed room leaves its occupancy sensor behind (entities are not tied to subentries)."""
    keep = {f"{entry.entry_id}_room"} | {f"{entry.entry_id}_occupancy_{r[CONF_AREA]}" for r in rooms}
    registry = er.async_get(hass)
    for ent in er.async_entries_for_config_entry(registry, entry.entry_id):
        if ent.unique_id not in keep:
            registry.async_remove(ent.entity_id)
