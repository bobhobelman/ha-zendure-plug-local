"""Set the shutoff delay in whole minutes."""

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.const import UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN, SHUTOFF_DELAY
from .coordinator import PlugConfigEntry
from .entity import PlugEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PlugConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Register the delayed shutoff duration."""
    async_add_entities([PlugShutoffDelay(entry)])


class PlugShutoffDelay(PlugEntity, NumberEntity):
    """Represent the app's hour-and-minute timer as minutes."""

    _attr_device_class = NumberDeviceClass.DURATION
    _attr_entity_category = EntityCategory.CONFIG
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = 1
    _attr_native_max_value = 1439
    _attr_native_step = 1
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES
    _attr_translation_key = "shutoff_delay"

    def __init__(self, entry: PlugConfigEntry) -> None:
        super().__init__(entry, SHUTOFF_DELAY)

    @property
    def available(self) -> bool:
        return super().available and self.native_value is not None

    @property
    def native_value(self) -> int | float | None:
        return self.coordinator.data.get(SHUTOFF_DELAY)

    async def async_set_native_value(self, value: float) -> None:
        if (
            not self.native_min_value <= value <= self.native_max_value
            or int(value) != value
        ):
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="invalid_delay"
            )
        await self.coordinator.async_set_property(SHUTOFF_DELAY, int(value))
