"""One occupancy sensor per room: on while the person is there."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.config_entries import ConfigSubentry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import slugify

from . import RoomTrailConfigEntry
from .const import CONF_AREA, SUBENTRY_ROOM
from .entity import RoomTrailEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: RoomTrailConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    # All rooms share the person's device, so the entities stay on the entry, not on their subentry.
    async_add_entities(
        RoomOccupancy(entry, sub) for sub in entry.subentries.values() if sub.subentry_type == SUBENTRY_ROOM
    )


class RoomOccupancy(RoomTrailEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.OCCUPANCY

    def __init__(self, entry: RoomTrailConfigEntry, sub: ConfigSubentry) -> None:
        self._area: str = sub.data[CONF_AREA]
        super().__init__(entry, f"occupancy_{self._area}")
        self._attr_name = sub.title
        # the id a new sensor gets: one prefix for all rooms and the area id, not whatever the area is called
        self.entity_id = f"binary_sensor.{slugify(entry.title)}_room_{slugify(self._area)}"

    @property
    def is_on(self) -> bool:
        return self.tracker.snapshot.room == self._area
