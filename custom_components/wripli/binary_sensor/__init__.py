"""Binary sensor platform for wripli."""

from typing import TYPE_CHECKING

from .problem import ENTITY_DESCRIPTIONS, WripliProblemSensor

# Read-only platform: the coordinator already serializes the fetch.
PARALLEL_UPDATES = 0

if TYPE_CHECKING:
    from custom_components.wripli.data import WripliConfigEntry
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WripliConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the binary_sensor platform."""
    coordinator = entry.runtime_data.coordinator
    async_add_entities(
        WripliProblemSensor(coordinator, mac, description)
        for mac in coordinator.data
        for description in ENTITY_DESCRIPTIONS
    )
