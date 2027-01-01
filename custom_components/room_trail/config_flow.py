"""Config flow: one entry per person, one subentry per room."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.components.binary_sensor import DOMAIN as BINARY_SENSOR, BinarySensorDeviceClass
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentry,
    ConfigSubentryFlow,
    SubentryFlowResult,
)
from homeassistant.core import callback
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers.selector import (
    AreaSelector,
    AreaSelectorConfig,
    DeviceSelector,
    DeviceSelectorConfig,
    DeviceFilterSelectorConfig,
    EntitySelector,
    EntitySelectorConfig,
)

from .const import (
    CONF_ACTIONS,
    CONF_AREA,
    CONF_DOORS,
    CONF_MEDIA,
    CONF_MOTION,
    CONF_NEIGHBORS,
    CONF_PERSON,
    CONF_PHONE_TRACKER,
    CONF_PHONES,
    CONF_SCANNERS,
    ENTITY_KEYS,
    DOMAIN,
    SUBENTRY_ROOM,
)

PERSON_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_PERSON): EntitySelector(EntitySelectorConfig(domain="person")),
        vol.Optional(CONF_PHONE_TRACKER): EntitySelector(EntitySelectorConfig(domain="device_tracker")),
    }
)


def _binary(*classes: BinarySensorDeviceClass) -> EntitySelector:
    config = EntitySelectorConfig(domain=BINARY_SENSOR, multiple=True)
    if classes:
        config = EntitySelectorConfig(domain=BINARY_SENSOR, device_class=[str(c) for c in classes], multiple=True)
    return EntitySelector(config)


ROOM_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_AREA): AreaSelector(),
        vol.Required(CONF_NEIGHBORS, default=[]): AreaSelector(AreaSelectorConfig(multiple=True)),
        vol.Optional(CONF_MOTION, default=[]): _binary(
            BinarySensorDeviceClass.MOTION, BinarySensorDeviceClass.OCCUPANCY, BinarySensorDeviceClass.PRESENCE
        ),
        vol.Optional(CONF_DOORS, default=[]): _binary(
            BinarySensorDeviceClass.DOOR,
            BinarySensorDeviceClass.OPENING,
            BinarySensorDeviceClass.WINDOW,
            BinarySensorDeviceClass.GARAGE_DOOR,
        ),
        # phone-near sensors often have no device class (ESPHome ble_presence)
        vol.Optional(CONF_PHONES, default=[]): _binary(),
        vol.Optional(CONF_SCANNERS, default=[]): DeviceSelector(
            DeviceSelectorConfig(filter=[DeviceFilterSelectorConfig(integration="bluetooth")], multiple=True)
        ),
        vol.Optional(CONF_MEDIA, default=[]): EntitySelector(EntitySelectorConfig(domain="media_player", multiple=True)),
        # also plain sensors: agents on a computer often report ON/OFF as text
        vol.Optional(CONF_ACTIONS, default=[]): EntitySelector(
            EntitySelectorConfig(domain=[BINARY_SENSOR, "sensor", "input_boolean"], multiple=True)
        ),
    }
)


class RoomTrailConfigFlow(ConfigFlow, domain=DOMAIN):
    """One entry per person."""

    @classmethod
    @callback
    def async_get_supported_subentry_types(cls, config_entry: ConfigEntry) -> dict[str, type[ConfigSubentryFlow]]:
        return {SUBENTRY_ROOM: RoomSubentryFlow}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Pick the person; rooms are added afterwards."""
        if user_input is not None:
            await self.async_set_unique_id(user_input[CONF_PERSON])
            self._abort_if_unique_id_configured()
            state = self.hass.states.get(user_input[CONF_PERSON])
            title = state.name if state else user_input[CONF_PERSON]
            return self.async_create_entry(title=title, data=user_input)
        return self.async_show_form(step_id="user", data_schema=PERSON_SCHEMA)

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Change the phone tracker; the person stays."""
        entry = self._get_reconfigure_entry()
        if user_input is not None:
            await self.async_set_unique_id(user_input[CONF_PERSON])
            self._abort_if_unique_id_mismatch(reason="person_changed")
            return self.async_update_and_abort(entry, data=user_input)  # the update listener reloads
        return self.async_show_form(
            step_id="reconfigure", data_schema=self.add_suggested_values_to_schema(PERSON_SCHEMA, entry.data)
        )


class RoomSubentryFlow(ConfigSubentryFlow):
    """A room: its area, the areas it connects to and its sensors."""

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        return await self._step("user", user_input)

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        return await self._step("reconfigure", user_input)

    async def _step(self, step_id: str, user_input: dict[str, Any] | None) -> SubentryFlowResult:
        errors: dict[str, str] = {}
        current = self._get_reconfigure_subentry() if step_id == "reconfigure" else None
        if user_input is not None:
            area = user_input[CONF_AREA]
            user_input[CONF_NEIGHBORS] = [n for n in user_input[CONF_NEIGHBORS] if n != area]
            others = [sub for sub in self._get_entry().subentries.values() if sub is not current]
            if any(sub.unique_id == area for sub in others):
                errors[CONF_AREA] = "already_configured"
            # one sensor, one room, one role: the tracker maps each entity (and scanner) to a single area and kind
            taken = {e for sub in others for key in ENTITY_KEYS for e in sub.data.get(key, [])}
            seen: set[str] = set()
            for key in ENTITY_KEYS:
                own = set(user_input.get(key, []))
                if own & taken:
                    errors[key] = "used_in_other_room"
                elif own & seen:
                    errors[key] = "used_twice"
                seen |= own
            if set(user_input.get(CONF_SCANNERS, [])) & {e for sub in others for e in sub.data.get(CONF_SCANNERS, [])}:
                errors[CONF_SCANNERS] = "used_in_other_room"
            if not errors:
                entry = ar.async_get(self.hass).async_get_area(area)
                title = entry.name if entry else area
                if current is None:
                    return self.async_create_entry(title=title, data=user_input, unique_id=area)
                if current.unique_id != area:
                    self._rename_neighbor(current.unique_id, area, others)
                return self.async_update_and_abort(
                    self._get_entry(), current, title=title, data=user_input, unique_id=area
                )
        suggested = user_input if user_input is not None else (dict(current.data) if current else None)
        return self.async_show_form(
            step_id=step_id,
            data_schema=self.add_suggested_values_to_schema(ROOM_SCHEMA, suggested),
            errors=errors,
        )

    def _rename_neighbor(self, old: str | None, new: str, others: list[ConfigSubentry]) -> None:
        """A room moved to another area: the rooms that named the old area as neighbour follow."""
        for sub in others:
            neighbors = sub.data.get(CONF_NEIGHBORS, [])
            if old in neighbors:
                data = {**sub.data, CONF_NEIGHBORS: [new if n == old else n for n in neighbors if n != sub.unique_id]}
                self.hass.config_entries.async_update_subentry(self._get_entry(), sub, data=data)
