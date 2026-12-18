"""Identify a Smart Plug Pro by briefly blinking its indicator."""

from homeassistant.components.button import ButtonDeviceClass, ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import INDICATOR
from .coordinator import PlugConfigEntry
from .entity import PlugEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PlugConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Register one Identify button for each plug."""
    async_add_entities([PlugIdentifyButton(entry)])


class PlugIdentifyButton(PlugEntity, ButtonEntity):
    """Blink the plug's indicator without changing its relay."""

    _attr_device_class = ButtonDeviceClass.IDENTIFY
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_translation_key = "identify"

    def __init__(self, entry: PlugConfigEntry) -> None:
        super().__init__(entry, "identify")

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.data.get(INDICATOR) in (0, 1)

    async def async_press(self) -> None:
        """Request the indicator pulses."""
        await self.coordinator.async_identify()
