"""Water usage and regeneration sensor descriptions for wripli."""

from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.const import UnitOfTime, UnitOfVolume, UnitOfVolumeFlowRate

from .entity import WripliSensorEntityDescription

ENTITY_DESCRIPTIONS: tuple[WripliSensorEntityDescription, ...] = (
    WripliSensorEntityDescription(
        key="current_flow",
        translation_key="current_flow",
        device_class=SensorDeviceClass.VOLUME_FLOW_RATE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfVolumeFlowRate.GALLONS_PER_MINUTE,
        suggested_display_precision=1,
        value_fn=lambda device: device.current_flow,
    ),
    WripliSensorEntityDescription(
        key="water_used_today",
        translation_key="water_used_today",
        device_class=SensorDeviceClass.WATER,
        # The portal starts the count again every day.
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfVolume.GALLONS,
        suggested_display_precision=0,
        value_fn=lambda device: device.water_used_today,
    ),
    WripliSensorEntityDescription(
        key="peak_flow_7d",
        translation_key="peak_flow_7d",
        device_class=SensorDeviceClass.VOLUME_FLOW_RATE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfVolumeFlowRate.GALLONS_PER_MINUTE,
        suggested_display_precision=1,
        value_fn=lambda device: device.peak_flow_7d,
    ),
    WripliSensorEntityDescription(
        key="capacity_remaining",
        translation_key="capacity_remaining",
        device_class=SensorDeviceClass.VOLUME_STORAGE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfVolume.GALLONS,
        suggested_display_precision=0,
        value_fn=lambda device: device.capacity_remaining,
    ),
    WripliSensorEntityDescription(
        key="days_to_regeneration",
        translation_key="days_to_regeneration",
        # Not DURATION: the portal counts the days down, and a duration must not change just because time passes.
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTime.DAYS,
        suggested_display_precision=0,
        value_fn=lambda device: device.days_to_regeneration,
    ),
)
