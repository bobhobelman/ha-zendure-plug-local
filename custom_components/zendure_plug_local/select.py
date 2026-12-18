"""Settings with the same discrete choices as the Zendure app."""

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import (
    OUTPUT_LIMIT,
    POWER_ON_BEHAVIOR,
    POWER_ON_STATES,
    PROTECTION_DURATION,
    PROTECTION_POWER,
)
from .coordinator import PlugConfigEntry
from .entity import PlugEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PlugConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Register settings with irregular or named options."""
    async_add_entities(
        [
            PlugSettingSelect(
                entry, POWER_ON_BEHAVIOR, "power_on_behavior", POWER_ON_STATES
            ),
            PlugSettingSelect(
                entry,
                OUTPUT_LIMIT,
                "output_limit",
                {value: f"{value} W" for value in (*range(100, 3601, 100), 3680)},
            ),
            PlugSettingSelect(
                entry,
                PROTECTION_POWER,
                "protection_power",
                {value: f"{value} W" for value in (*range(2, 21), *range(40, 201, 20))},
            ),
            PlugSettingSelect(
                entry,
                PROTECTION_DURATION,
                "protection_duration",
                {
                    value: f"{value} min"
                    for value in (*range(1, 21), *range(30, 301, 10))
                },
            ),
        ]
    )


class PlugSettingSelect(PlugEntity, SelectEntity):
    """Write an app-supported option and display the reported selection."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self,
        entry: PlugConfigEntry,
        key: str,
        translation_key: str,
        choices: dict[int, str],
    ) -> None:
        super().__init__(entry, key)
        self._key = key
        self._choices = choices
        self._values = {option: value for value, option in choices.items()}
        self._attr_options = list(self._values)
        self._attr_translation_key = translation_key

    @property
    def available(self) -> bool:
        return super().available and self._key in self.coordinator.data

    @property
    def current_option(self) -> str | None:
        value = self.coordinator.data.get(self._key)
        return (
            self._choices.get(int(value))
            if value is not None and value == int(value)
            else None
        )

    async def async_select_option(self, option: str) -> None:
        await self.coordinator.async_set_property(self._key, self._values[option])
