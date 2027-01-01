"""Person entry and room subentries."""

from __future__ import annotations

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import MockConfigEntry

from custom_components.room_trail.const import DOMAIN, SUBENTRY_ROOM

from .conftest import PERSON


async def test_user_flow(hass: HomeAssistant) -> None:
    hass.states.async_set(PERSON, "home", {"friendly_name": "Alex"})
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"person": PERSON})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Alex" and result["data"] == {"person": PERSON}
    again = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    again = await hass.config_entries.flow.async_configure(again["flow_id"], {"person": PERSON})
    assert again["type"] is FlowResultType.ABORT and again["reason"] == "already_configured"


async def test_room_subentry(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    hass.states.async_set(PERSON, "home")
    hass.states.async_set("binary_sensor.office_radar", "off", {"device_class": "occupancy"})
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    sub = next(s for s in entry.subentries.values() if s.unique_id == "hall")

    # an area that is already a room is refused
    result = await hass.config_entries.subentries.async_init((entry.entry_id, SUBENTRY_ROOM), context={"source": SOURCE_USER})
    result = await hass.config_entries.subentries.async_configure(result["flow_id"], {"area": "office", "neighbors": []})
    assert result["errors"] == {"area": "already_configured"}

    # a new room through the dialog gets its occupancy sensor after the reload
    ar.async_get(hass).async_create("Bath")
    result = await hass.config_entries.subentries.async_init((entry.entry_id, SUBENTRY_ROOM), context={"source": SOURCE_USER})
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"area": "bath", "neighbors": ["hall"], "motion": ["binary_sensor.bath_pir"], "scanners": []}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert hass.states.get("binary_sensor.alex_room_bath") is not None

    result = await entry.start_subentry_reconfigure_flow(hass, sub.subentry_id)
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"],
        {"area": "hall", "neighbors": ["office", "hall", "kitchen"], "motion": ["binary_sensor.hall_pir"]},
    )
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert entry.subentries[sub.subentry_id].data["neighbors"] == ["office", "kitchen"]  # itself dropped


async def test_removed_room_drops_its_sensor(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    hass.states.async_set(PERSON, "home")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("binary_sensor.alex_room_kitchen") is not None
    sub = next(s for s in entry.subentries.values() if s.unique_id == "kitchen")
    assert hass.config_entries.async_remove_subentry(entry, sub.subentry_id)
    await hass.async_block_till_done()
    assert er.async_get(hass).async_get("binary_sensor.alex_room_kitchen") is None
    assert hass.states.get("binary_sensor.alex_room_office") is not None


async def test_reconfigure_adds_tracker_keeps_person(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    hass.states.async_set(PERSON, "home")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"person": "person.other"})
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "person_changed"
    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"person": PERSON, "phone_tracker": "device_tracker.alex_phone"}
    )
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "reconfigure_successful"
    assert entry.data["phone_tracker"] == "device_tracker.alex_phone"


async def test_sensor_in_two_rooms_refused_and_area_rename_followed(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    hass.states.async_set(PERSON, "home")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    result = await hass.config_entries.subentries.async_init((entry.entry_id, SUBENTRY_ROOM), context={"source": SOURCE_USER})
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"area": "bath", "neighbors": [], "motion": ["binary_sensor.hall_pir"]}
    )
    assert result["errors"] == {"motion": "used_in_other_room"}
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"area": "bath", "neighbors": [], "media": ["media_player.living_tv"]}
    )
    assert result["errors"] == {"media": "used_in_other_room"}
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"area": "bath", "neighbors": [], "actions": ["binary_sensor.office_radar"]}
    )
    assert result["errors"] == {"actions": "used_in_other_room"}
    result = await hass.config_entries.subentries.async_configure(  # the hall's motion sensor as a door of the bath
        result["flow_id"], {"area": "bath", "neighbors": [], "doors": ["binary_sensor.hall_pir"]}
    )
    assert result["errors"] == {"doors": "used_in_other_room"}
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"],
        {"area": "bath", "neighbors": [], "motion": ["binary_sensor.bath_pir"], "phones": ["binary_sensor.bath_pir"]},
    )
    assert result["errors"] == {"phones": "used_twice"}

    # kitchen moves to the bath area: living named kitchen as neighbour and now names bath
    ar.async_get(hass).async_create("Bath")
    kitchen = next(s for s in entry.subentries.values() if s.unique_id == "kitchen")
    result = await entry.start_subentry_reconfigure_flow(hass, kitchen.subentry_id)
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"area": "bath", "neighbors": [], "motion": ["binary_sensor.kitchen_pir"]}
    )
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    living = next(s for s in entry.subentries.values() if s.unique_id == "living")
    assert living.data["neighbors"] == ["bath"]
    assert entry.subentries[kitchen.subentry_id].unique_id == "bath"
