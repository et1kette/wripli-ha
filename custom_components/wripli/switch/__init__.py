"""Switch platform for wripli."""

from typing import TYPE_CHECKING

from .vacation_mode import ENTITY_DESCRIPTIONS, WripliVacationModeSwitch

# Acts on the device: the coordinator does not limit outbound calls.
PARALLEL_UPDATES = 1

if TYPE_CHECKING:
    from custom_components.wripli.data import WripliConfigEntry
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WripliConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the switch platform."""
    coordinator = entry.runtime_data.coordinator
    async_add_entities(
        WripliVacationModeSwitch(coordinator, mac, description)
        for mac in coordinator.data
        for description in ENTITY_DESCRIPTIONS
    )
