"""Sensors for plug telemetry and read-only settings."""

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import UnitOfEnergy, UnitOfPower, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import (
    ENERGY,
    OUTPUT_LIMIT,
    POWER,
    POWER_ON_BEHAVIOR,
    PROTECTION_DURATION,
    PROTECTION_POWER,
    SHUTOFF_DELAY,
)
from .coordinator import PlugConfigEntry
from .entity import PlugEntity

POWER_ON_STATES = {0: "off", 1: "on", 2: "restore"}

SENSORS = (
    SensorEntityDescription(
        key=POWER,
        translation_key="power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorEntityDescription(
        key=ENERGY,
        translation_key="energy",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.WATT_HOUR,
        state_class=SensorStateClass.TOTAL_INCREASING,
    ),
    SensorEntityDescription(
        key=OUTPUT_LIMIT,
        translation_key="output_limit",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SensorEntityDescription(
        key=POWER_ON_BEHAVIOR,
        translation_key="power_on_behavior",
        device_class=SensorDeviceClass.ENUM,
        options=list(POWER_ON_STATES.values()),
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SensorEntityDescription(
        key=PROTECTION_POWER,
        translation_key="protection_power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SensorEntityDescription(
        key=PROTECTION_DURATION,
        translation_key="protection_duration",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SensorEntityDescription(
        key=SHUTOFF_DELAY,
        translation_key="shutoff_delay",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PlugConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the plug's numeric and enum sensors."""
    async_add_entities(PlugSensor(entry, description) for description in SENSORS)


class PlugSensor(PlugEntity, SensorEntity):
    """Expose one value reported by the plug."""

    def __init__(
        self, entry: PlugConfigEntry, description: SensorEntityDescription
    ) -> None:
        super().__init__(entry, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> int | float | str | None:
        """Return the most recent value."""
        value = self.coordinator.data.get(self.entity_description.key)
        if self.entity_description.key == POWER_ON_BEHAVIOR:
            return POWER_ON_STATES.get(value) if value is not None else None
        return value
