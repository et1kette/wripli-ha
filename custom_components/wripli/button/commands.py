"""Command buttons for wripli: regenerate now and silence alarms."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from custom_components.wripli.api import WripliApiClient
from custom_components.wripli.entity import WripliEntity
from homeassistant.components.button import ButtonEntity, ButtonEntityDescription


@dataclass(frozen=True, kw_only=True)
class WripliButtonEntityDescription(ButtonEntityDescription):
    """Describes a button and the command it sends."""

    press_fn: Callable[[WripliApiClient, str], Awaitable[None]]


ENTITY_DESCRIPTIONS: tuple[WripliButtonEntityDescription, ...] = (
    WripliButtonEntityDescription(
        key="regenerate_now",
        translation_key="regenerate_now",
        press_fn=lambda client, mac: client.async_regenerate_now(mac),
    ),
    WripliButtonEntityDescription(
        key="silence_alarms",
        translation_key="silence_alarms",
        press_fn=lambda client, mac: client.async_silence_alarms(mac),
    ),
)


class WripliButton(ButtonEntity, WripliEntity):
    """Button that sends one command to the device."""

    entity_description: WripliButtonEntityDescription

    async def async_press(self) -> None:
        """Send the command."""
        await self._async_write(self.entity_description.press_fn, f"{self.entity_description.key}_failed")
