"""Vacation mode switch for wripli."""

from typing import Any

from custom_components.wripli.entity import WripliEntity
from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription

ENTITY_DESCRIPTIONS: tuple[SwitchEntityDescription, ...] = (
    SwitchEntityDescription(
        key="vacation_mode",
        translation_key="vacation_mode",
    ),
)


class WripliVacationModeSwitch(SwitchEntity, WripliEntity):
    """Switch for the device's vacation mode."""

    @property
    def is_on(self) -> bool | None:
        """Return True while vacation mode is on."""
        return self.device.on_vacation

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn vacation mode on."""
        await self._async_write(
            lambda client, mac: client.async_set_vacation(mac, on_vacation=True),
            "vacation_mode_failed",
        )

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn vacation mode off."""
        await self._async_write(
            lambda client, mac: client.async_set_vacation(mac, on_vacation=False),
            "vacation_mode_failed",
        )
