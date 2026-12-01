"""
Diagnostics support for wripli.

https://contributors.home-assistant.io/core/integrations/diagnostics/
"""

from dataclasses import asdict
from typing import TYPE_CHECKING, Any

from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.helpers.redact import async_redact_data

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .data import WripliConfigEntry

# The device name is the location the owner gave it in the portal, usually a street address. Water use hour by hour
# shows when someone is at home.
TO_REDACT = {CONF_EMAIL, CONF_PASSWORD, "mac", "name", "ssid", "hourly_usage"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,
    entry: WripliConfigEntry,
) -> dict[str, Any]:
    """
    Return diagnostics for a config entry.

    Returns:
        The redacted entry configuration and the current coordinator state.

    """
    coordinator = entry.runtime_data.coordinator

    return {
        "entry": {
            "version": entry.version,
            "minor_version": entry.minor_version,
            "state": str(entry.state),
            "data": async_redact_data(entry.data, TO_REDACT),
        },
        "coordinator": {
            "last_update_success": coordinator.last_update_success,
            "update_interval": str(coordinator.update_interval),
            "last_exception": str(coordinator.last_exception) if coordinator.last_exception else None,
            # A list, not the MAC-keyed mapping: redaction reaches values only, never keys.
            "devices": [async_redact_data(asdict(device), TO_REDACT) for device in (coordinator.data or {}).values()],
        },
    }
