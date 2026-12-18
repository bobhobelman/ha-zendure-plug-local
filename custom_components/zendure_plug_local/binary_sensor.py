"""Read-only binary states from the plug."""

from homeassistant.components.binary_sensor import (
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import (
    CHILD_LOCK,
    INDICATOR,
    PROTECTION_ENABLED,
    RELAY,
    SHUTOFF_DELAY_ENABLED,
)
from .coordinator import PlugConfigEntry
from .entity import PlugEntity

BINARY_SENSORS = (
    BinarySensorEntityDescription(key=RELAY, translation_key="relay"),
    BinarySensorEntityDescription(
        key=INDICATOR,
        translation_key="indicator",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    BinarySensorEntityDescription(
        key=CHILD_LOCK,
        translation_key="child_lock",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    BinarySensorEntityDescription(
        key=PROTECTION_ENABLED,
        translation_key="charging_protection",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    BinarySensorEntityDescription(
        key=SHUTOFF_DELAY_ENABLED,
        translation_key="delayed_shutoff",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PlugConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the plug's binary sensors."""
    async_add_entities(
        PlugBinarySensor(entry, description) for description in BINARY_SENSORS
    )


class PlugBinarySensor(PlugEntity, BinarySensorEntity):
    """Expose one binary state reported by the plug."""

    def __init__(
        self, entry: PlugConfigEntry, description: BinarySensorEntityDescription
    ) -> None:
        super().__init__(entry, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool | None:
        """Convert the wire value to a binary state."""
        value = self.coordinator.data.get(self.entity_description.key)
        return value == 1 if value in (0, 1) else None
