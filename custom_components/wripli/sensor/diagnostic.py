"""Diagnostic sensor descriptions for wripli."""

from homeassistant.components.sensor import SensorStateClass
from homeassistant.const import EntityCategory

from .entity import WripliSensorEntityDescription

ENTITY_DESCRIPTIONS: tuple[WripliSensorEntityDescription, ...] = (
    WripliSensorEntityDescription(
        key="error_count",
        translation_key="error_count",
        entity_category=EntityCategory.DIAGNOSTIC,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda device: device.error_count,
    ),
    WripliSensorEntityDescription(
        key="wifi_network",
        translation_key="wifi_network",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda device: device.ssid,
    ),
)
