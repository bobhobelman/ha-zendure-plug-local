"""Poll the plug in short batches and keep its Home Assistant entities in sync."""

import asyncio
import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    CONF_POLL_INTERVAL,
    DEFAULT_POLL_INTERVAL,
    DOMAIN,
    INDICATOR,
    MEASUREMENT_FIELDS,
    POWER,
    PROTECTION_ENABLED,
    RELAY,
    SETTING_GROUPS,
    SHUTOFF_DELAY_ENABLED,
    WRITE_TOGETHER,
)
from .mqtt_client import PlugClient, PlugValues

_LOGGER = logging.getLogger(__name__)

type PlugConfigEntry = ConfigEntry[PlugCoordinator]


class PlugCoordinator(DataUpdateCoordinator[PlugValues]):
    """Share one connection and state snapshot across the plug's entities."""

    def __init__(
        self, hass: HomeAssistant, entry: PlugConfigEntry, client: PlugClient
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(
                seconds=entry.options.get(CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL)
            ),
        )
        self.client = client
        self._operation_lock = asyncio.Lock()

    async def _async_update_data(self) -> PlugValues:
        async with self._operation_lock:
            try:
                try:
                    values = await self.client.async_read(MEASUREMENT_FIELDS)
                except TimeoutError:
                    values = await self.client.async_read(MEASUREMENT_FIELDS)
                for group in SETTING_GROUPS:
                    try:
                        values.update(await self.client.async_read(group))
                    except TimeoutError:
                        _LOGGER.debug("No reply for optional properties %s", group)
            except (HomeAssistantError, TimeoutError) as err:
                raise UpdateFailed("The plug did not answer over MQTT") from err

        if POWER not in values or values.get(RELAY) not in (0, 1):
            raise UpdateFailed("The plug did not send power and relay state")
        return values

    async def async_set_relay(self, enabled: bool) -> None:
        """Set the outlet state explicitly."""
        await self.async_set_property(RELAY, int(enabled))

    async def async_set_property(self, key: str, value: int) -> None:
        """Write one setting and verify all transmitted values with a read."""
        group = next((fields for fields in WRITE_TOGETHER if key in fields), (key,))
        async with self._operation_lock:
            properties = {key: value}
            other_fields = tuple(field for field in group if field != key)
            if other_fields:
                try:
                    current = await self.client.async_read(other_fields)
                except TimeoutError:
                    current = {}
                if any(type(current.get(field)) is not int for field in other_fields):
                    raise HomeAssistantError(
                        translation_domain=DOMAIN,
                        translation_key="settings_unavailable",
                    )
                properties.update(
                    {field: int(current[field]) for field in other_fields}
                )
                if (
                    key in (SHUTOFF_DELAY_ENABLED, PROTECTION_ENABLED)
                    and value == 1
                    and any(properties[field] <= 0 for field in other_fields)
                ):
                    raise HomeAssistantError(
                        translation_domain=DOMAIN,
                        translation_key="configure_protection_first",
                    )

            values = await self._async_write_confirmed(properties)
            self.async_set_updated_data({**self.data, **values})

    async def async_identify(self) -> None:
        """Pulse the indicator twice and restore the plug's current setting."""
        async with self._operation_lock:
            try:
                original = (await self.client.async_read((INDICATOR,))).get(INDICATOR)
            except TimeoutError:
                original = None
            if original is None or original not in (0, 1):
                raise HomeAssistantError(
                    translation_domain=DOMAIN, translation_key="settings_unavailable"
                )
            previous = int(original)

            try:
                for value in (1 - previous, previous, 1 - previous):
                    await self._async_write_confirmed({INDICATOR: value})
                    await asyncio.sleep(0.65)
            finally:
                try:
                    values = await self._async_write_confirmed({INDICATOR: previous})
                except HomeAssistantError as error:
                    raise HomeAssistantError(
                        translation_domain=DOMAIN,
                        translation_key="indicator_restore_failed",
                    ) from error
                self.async_set_updated_data({**self.data, **values})

    async def _async_write_confirmed(self, properties: dict[str, int]) -> PlugValues:
        await self.client.async_write(properties)
        fields = tuple(properties)
        for _ in range(3):
            await asyncio.sleep(0.35)
            try:
                values = await self.client.async_read(fields)
            except TimeoutError:
                continue
            if all(
                values.get(field) == expected for field, expected in properties.items()
            ):
                return values

        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="relay_unconfirmed"
            if RELAY in properties
            else "setting_unconfirmed",
        )
