"""A made-up flat (the repo is public, no real entity ids)."""

from __future__ import annotations

from collections.abc import Iterator
from unittest.mock import patch

import pytest
from pytest_homeassistant.common import MockConfigEntry

from homeassistant.config_entries import ConfigSubentryData
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar

from custom_components.room_trail.const import DOMAIN, SUBENTRY_ROOM

PERSON = "person.alex"
ROOMS = {
    "hall": {"neighbors": ["office", "living"], "motion": ["binary_sensor.hall_pir"]},
    "office": {"neighbors": [], "motion": ["binary_sensor.office_radar"], "phones": ["binary_sensor.office_phone"]},
    "living": {
        "neighbors": ["kitchen"],
        "doors": ["binary_sensor.living_door"],
        "phones": ["binary_sensor.living_phone"],
        "media": ["media_player.living_tv"],
    },
    "kitchen": {"neighbors": [], "motion": ["binary_sensor.kitchen_pir"]},
}


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Load custom_components/room_trail."""


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock() -> Iterator[Clock]:
    """The engine clock, moved by hand."""
    c = Clock()
    with patch("custom_components.room_trail.tracker.monotonic", c):
        yield c


@pytest.fixture
def areas(hass: HomeAssistant) -> None:
    reg = ar.async_get(hass)
    for area_id in ROOMS:
        reg.async_create(area_id.capitalize())


@pytest.fixture
def entry(hass: HomeAssistant, areas: None) -> MockConfigEntry:
    reg = ar.async_get(hass)
    subentries = []
    for room, cfg in ROOMS.items():
        area = reg.async_get_area_by_name(room.capitalize())
        assert area is not None and area.id == room
        subentries.append(
            ConfigSubentryData(
                data={"area": room, "motion": [], "doors": [], "phones": [], **cfg},
                subentry_type=SUBENTRY_ROOM,
                title=area.name,
                unique_id=room,
            )
        )
    entry = MockConfigEntry(domain=DOMAIN, title="Alex", data={"person": PERSON}, unique_id=PERSON,
                            subentries_data=subentries)
    entry.add_to_hass(hass)
    return entry
