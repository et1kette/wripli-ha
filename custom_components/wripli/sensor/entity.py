"""Sensor entity for wripli."""

from collections.abc import Callable
from dataclasses import dataclass

from custom_components.wripli.api import WripliDevice
from custom_components.wripli.entity import WripliEntity
from homeassistant.components.sensor import SensorEntity, SensorEntityDescription
from homeassistant.helpers.typing import StateType


@dataclass(frozen=True, kw_only=True)
class WripliSensorEntityDescription(SensorEntityDescription):
    """Describes a sensor and how to read it from a device."""

    value_fn: Callable[[WripliDevice], StateType]


class WripliSensor(SensorEntity, WripliEntity):
    """Sensor backed by one value of a device."""

    entity_description: WripliSensorEntityDescription

    @property
    def native_value(self) -> StateType:
        """Return the value read from the device."""
        return self.entity_description.value_fn(self.device)
