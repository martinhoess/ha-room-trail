"""The room of the person."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import STATE_NOT_HOME
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoredExtraData, RestoreEntity

from . import RoomTrailConfigEntry
from .const import ATTR_ON
from .engine import REASON_AWAY
from .entity import RoomTrailEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: RoomTrailConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([RoomSensor(entry)])


class RoomSensor(RoomTrailEntity, SensorEntity, RestoreEntity):
    """State is the area id of the room, not_home when away, unknown until the first sign ever. Home Assistant keeps
    the last state, async_setup_entry hands it to the tracker."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_translation_key = "room"

    def __init__(self, entry: RoomTrailConfigEntry) -> None:
        super().__init__(entry, "room")
        self._attr_options = [*self.tracker.areas, STATE_NOT_HOME]

    @property
    def native_value(self) -> str | None:
        snap = self.tracker.snapshot
        if snap.room is None:
            return STATE_NOT_HOME if snap.reason == REASON_AWAY else None
        return snap.room

    @property
    def extra_restore_state_data(self) -> RestoredExtraData:
        return RestoredExtraData({ATTR_ON: self.tracker.on_to_store()})

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        snap = self.tracker.snapshot
        return {
            "area_name": self.tracker.area_name(snap.room),
            "reason": snap.reason,
            "via": list(snap.via),
            "candidate": snap.candidate,
            "since": snap.changed.isoformat() if snap.changed else None,
            "stuck_sensors": list(snap.stuck),
        }
