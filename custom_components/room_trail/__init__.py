"""Room Trail: which room a person is in, from motion, doors and the way rooms connect."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from .const import CONF_AREA, CONF_PERSON, CONF_PHONE_TRACKER, SUBENTRY_ROOM
from .tracker import RoomTracker

PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR]

type RoomTrailConfigEntry = ConfigEntry[RoomTracker]


async def async_setup_entry(hass: HomeAssistant, entry: RoomTrailConfigEntry) -> bool:
    """Build the tracker from the rooms (subentries) and start following states."""
    rooms = [dict(sub.data) for sub in entry.subentries.values() if sub.subentry_type == SUBENTRY_ROOM]
    tracker = RoomTracker(hass, entry.entry_id, entry.data[CONF_PERSON], rooms, entry.data.get(CONF_PHONE_TRACKER))
    entry.runtime_data = tracker
    _remove_old_rooms(hass, entry, rooms)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(tracker.start())
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: RoomTrailConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_reload(hass: HomeAssistant, entry: RoomTrailConfigEntry) -> None:
    """Rooms added, changed or removed: rebuild the graph (the engine starts fresh)."""
    await hass.config_entries.async_reload(entry.entry_id)


def _remove_old_rooms(hass: HomeAssistant, entry: RoomTrailConfigEntry, rooms: list[dict]) -> None:
    """A removed room leaves its occupancy sensor behind (entities are not tied to subentries)."""
    keep = {f"{entry.entry_id}_room"} | {f"{entry.entry_id}_occupancy_{r[CONF_AREA]}" for r in rooms}
    registry = er.async_get(hass)
    for ent in er.async_entries_for_config_entry(registry, entry.entry_id):
        if ent.unique_id not in keep:
            registry.async_remove(ent.entity_id)
