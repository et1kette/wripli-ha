"""Sensor entity for wripli."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from custom_components.wripli.entity import WripliEntity
from homeassistant.components.sensor import SensorEntity, SensorEntityDescription
from homeassistant.helpers.typing import StateType


@dataclass(frozen=True, kw_only=True)
class WripliSensorEntityDescription(SensorEntityDescription):
    """Describes a sensor and how to read it from coordinator data."""

    value_fn: Callable[[dict[str, Any]], StateType]


class WripliSensor(SensorEntity, WripliEntity):
    """Sensor backed by one value in the coordinator payload."""

    entity_description: WripliSensorEntityDescription

    @property
    def native_value(self) -> StateType:
        """Return the value read from coordinator data."""
        return self.entity_description.value_fn(self.coordinator.data)
