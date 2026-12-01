"""Data update coordinator for wripli."""

from datetime import timedelta
from typing import TYPE_CHECKING

from custom_components.wripli.api import (
    WripliApiClientAuthenticationError,
    WripliApiClientError,
    WripliApiClientRateLimitError,
    WripliDevice,
)
from custom_components.wripli.const import DOMAIN, LOGGER
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

if TYPE_CHECKING:
    from custom_components.wripli.data import WripliConfigEntry
    from homeassistant.core import HomeAssistant

MIN_RETRY_AFTER = 10.0
# The portal refreshes today's usage hourly; flow and capacity are the values that move faster.
UPDATE_INTERVAL = timedelta(minutes=5)
# The portal publishes each hour 15-20 minutes after it ends. Reading yesterday's table until then keeps its last hour,
# which would otherwise never reach Home Assistant.
USAGE_DAY_GRACE = timedelta(minutes=45)


class WripliDataUpdateCoordinator(DataUpdateCoordinator[dict[str, WripliDevice]]):
    """Fetch every device of the account once per interval and hand them to the entities, keyed by MAC address."""

    config_entry: WripliConfigEntry

    def __init__(self, hass: HomeAssistant, config_entry: WripliConfigEntry) -> None:
        """Set up the coordinator for one config entry."""
        super().__init__(
            hass,
            LOGGER,
            name=DOMAIN,
            config_entry=config_entry,
            update_interval=UPDATE_INTERVAL,
            always_update=False,
        )

    async def _async_update_data(self) -> dict[str, WripliDevice]:
        """
        Fetch the current state of every device.

        Returns:
            The devices, keyed by MAC address.

        Raises:
            ConfigEntryAuthFailed: If the portal rejected the credentials; triggers reauth.
            UpdateFailed: If the fetch failed for any other reason; after a rate limit, it carries the wait the portal
                asked for.

        """
        usage_date = (dt_util.now() - USAGE_DAY_GRACE).date()
        try:
            return await self.config_entry.runtime_data.client.async_get_devices(usage_date)
        except WripliApiClientAuthenticationError as exception:
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN,
                translation_key="authentication_failed",
            ) from exception
        except WripliApiClientRateLimitError as exception:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="update_failed",
                retry_after=self._bounded_retry_after(exception.retry_after),
            ) from exception
        except WripliApiClientError as exception:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="update_failed",
            ) from exception

    def _bounded_retry_after(self, seconds: float) -> float:
        """
        Keep the wait a rate limit asks for between MIN_RETRY_AFTER and the regular update interval.

        Returns:
            The seconds until the next poll.

        """
        if self.update_interval:
            seconds = min(seconds, self.update_interval.total_seconds())
        return max(seconds, MIN_RETRY_AFTER)
