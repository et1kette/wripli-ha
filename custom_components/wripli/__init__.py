"""
Custom integration to integrate wripli with Home Assistant.

For more details about this integration, please refer to:
https://github.com/et1kette/wripli-ha
"""

from typing import TYPE_CHECKING

from homeassistant.const import CONF_EMAIL, CONF_PASSWORD, Platform
from homeassistant.helpers.aiohttp_client import async_create_clientsession
import homeassistant.helpers.config_validation as cv
from homeassistant.loader import async_get_loaded_integration

from .api import WripliApiClient
from .const import DOMAIN
from .coordinator import WripliDataUpdateCoordinator
from .coordinator.water_usage import water_usage_store
from .data import WripliData
from .service_actions import async_setup_services

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .data import WripliConfigEntry

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.SENSOR,
    Platform.SWITCH,
]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """
    Register the service actions.

    Returns:
        True once the actions are registered.

    """
    async_setup_services(hass)
    return True


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WripliConfigEntry,
) -> None:
    """Set up a config entry: fetch the first data, then forward every platform."""
    # A session of its own: the portal keeps the login in a cookie, which must not leak between accounts.
    client = WripliApiClient(
        email=entry.data[CONF_EMAIL],
        password=entry.data[CONF_PASSWORD],
        session=async_create_clientsession(hass),
    )

    coordinator = WripliDataUpdateCoordinator(hass, entry)

    entry.runtime_data = WripliData(
        client=client,
        integration=async_get_loaded_integration(hass, entry.domain),
        coordinator=coordinator,
    )

    await coordinator.async_config_entry_first_refresh()
    # After the first refresh, which finds the devices the connection checks in; before the platforms, so the
    # entities start with live flow and capacity.
    await coordinator.async_start_live_connection()

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)


async def async_unload_entry(
    hass: HomeAssistant,
    entry: WripliConfigEntry,
) -> None:
    """Unload a config entry."""
    await hass.config_entries.async_unload_platforms_or_raise(entry, PLATFORMS)


async def async_remove_entry(
    hass: HomeAssistant,
    entry: WripliConfigEntry,
) -> None:
    """Delete the water usage meters a removed config entry kept."""
    await water_usage_store(hass, entry.entry_id).async_remove()
