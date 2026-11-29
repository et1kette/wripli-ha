"""Base entity class for wripli."""

from typing import TYPE_CHECKING

from custom_components.wripli.api import WripliApiClientError
from custom_components.wripli.const import DOMAIN, MANUFACTURER
from custom_components.wripli.coordinator import WripliDataUpdateCoordinator
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo, format_mac
from homeassistant.helpers.update_coordinator import CoordinatorEntity

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from custom_components.wripli.api import WripliApiClient, WripliDevice
    from homeassistant.helpers.entity import EntityDescription

CONFIGURATION_URL = "https://wripli.com/"


class WripliEntity(CoordinatorEntity[WripliDataUpdateCoordinator]):
    """
    Base entity for one water treatment system of the account.

    The unique ID is `{mac}_{key}`, with the MAC address normalised by `format_mac`; the device is identified by the same
    MAC address.
    """

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: WripliDataUpdateCoordinator,
        mac: str,
        entity_description: EntityDescription,
    ) -> None:
        """Initialize the entity for the device with this MAC address, as the portal writes it."""
        super().__init__(coordinator)
        self.entity_description = entity_description
        self._mac = mac
        device = coordinator.data[mac]
        self._attr_unique_id = f"{format_mac(mac)}_{entity_description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, format_mac(mac))},
            connections={(CONNECTION_NETWORK_MAC, format_mac(mac))},
            name=device.name,
            manufacturer=MANUFACTURER,
            model=device.model,
            configuration_url=CONFIGURATION_URL,
        )

    @property
    def device(self) -> WripliDevice:
        """Return this entity's device from the latest poll."""
        return self.coordinator.data[self._mac]

    @property
    def available(self) -> bool:
        """Return False once the device is no longer on the account."""
        return super().available and self._mac in self.coordinator.data

    async def _async_write(
        self,
        call: Callable[[WripliApiClient, str], Awaitable[None]],
        translation_key: str,
    ) -> None:
        """
        Send a command for this device, then refresh the coordinator.

        Args:
            call: Receives the API client and the device's MAC address, and sends the command.
            translation_key: Key of the exception message used when the command fails.

        Raises:
            HomeAssistantError: If the portal cannot be reached or rejects the command.

        """
        try:
            await call(self.coordinator.config_entry.runtime_data.client, self._mac)
        except WripliApiClientError as exception:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key=translation_key,
            ) from exception

        await self.coordinator.async_request_refresh()
