"""Explicit outlet and configuration switches."""

from typing import Any

from homeassistant.components.switch import SwitchDeviceClass, SwitchEntity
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


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PlugConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Register the outlet switch and supported settings."""
    async_add_entities(
        [
            PlugSwitch(entry),
            PlugSettingSwitch(entry, INDICATOR, "indicator"),
            PlugSettingSwitch(entry, CHILD_LOCK, "child_lock"),
            PlugSettingSwitch(entry, SHUTOFF_DELAY_ENABLED, "delayed_shutoff"),
            PlugSettingSwitch(entry, PROTECTION_ENABLED, "charging_protection"),
        ]
    )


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


class PlugSettingSwitch(PlugEntity, SwitchEntity):
    """Change one binary configuration property."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, entry: PlugConfigEntry, key: str, translation_key: str) -> None:
        super().__init__(entry, key)
        self._key = key
        self._attr_translation_key = translation_key

    @property
    def available(self) -> bool:
        return super().available and self.is_on is not None

    @property
    def is_on(self) -> bool | None:
        value = self.coordinator.data.get(self._key)
        return value == 1 if value in (0, 1) else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_property(self._key, 1)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_property(self._key, 0)
