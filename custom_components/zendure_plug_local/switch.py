"""Optional explicit relay control."""

from typing import Any

from homeassistant.components.switch import SwitchDeviceClass, SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import RELAY
from .coordinator import PlugConfigEntry
from .entity import PlugEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PlugConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Register the optional outlet switch."""
    async_add_entities([PlugSwitch(entry)])


class PlugSwitch(PlugEntity, SwitchEntity):
    """Control the relay when the user has enabled this entity."""

    _attr_device_class = SwitchDeviceClass.OUTLET
    _attr_entity_registry_enabled_default = False
    _attr_translation_key = "outlet"

    def __init__(self, entry: PlugConfigEntry) -> None:
        super().__init__(entry, "outlet")

    @property
    def is_on(self) -> bool | None:
        """Expose the confirmed relay state."""
        value = self.coordinator.data.get(RELAY)
        return value == 1 if value in (0, 1) else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the outlet on."""
        await self.coordinator.async_set_relay(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the outlet off."""
        await self.coordinator.async_set_relay(False)
