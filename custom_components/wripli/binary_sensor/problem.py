"""Problem binary sensor for wripli."""

from custom_components.wripli.entity import WripliEntity
from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)

ENTITY_DESCRIPTIONS: tuple[BinarySensorEntityDescription, ...] = (
    BinarySensorEntityDescription(
        key="problem",
        device_class=BinarySensorDeviceClass.PROBLEM,
    ),
)


class WripliProblemSensor(BinarySensorEntity, WripliEntity):
    """Binary sensor that is on while the portal reports errors for the device."""

    @property
    def is_on(self) -> bool | None:
        """Return True when the device reports at least one error."""
        if self.device.error_count is None:
            return None
        return self.device.error_count > 0
