"""
Runtime data types for wripli.

Access pattern: entry.runtime_data.client / entry.runtime_data.coordinator
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.loader import Integration

    from .api import WripliApiClient
    from .coordinator import WripliDataUpdateCoordinator


type WripliConfigEntry = ConfigEntry[WripliData]


@dataclass
class WripliData:
    """Runtime data stored on the config entry after a successful setup."""

    client: WripliApiClient
    coordinator: WripliDataUpdateCoordinator
    integration: Integration
