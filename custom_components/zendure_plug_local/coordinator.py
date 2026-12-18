"""Poll the plug in short batches and keep its Home Assistant entities in sync."""

import asyncio
import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DOMAIN, MEASUREMENT_FIELDS, POWER, RELAY, SETTING_GROUPS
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
            update_interval=timedelta(seconds=30),
        )
        self.client = client
        self._operation_lock = asyncio.Lock()

    async def _async_update_data(self) -> PlugValues:
        async with self._operation_lock:
            try:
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
        """Confirm the requested relay state with a read before updating entities."""
        async with self._operation_lock:
            await self.client.async_set_relay(enabled)
            for _ in range(3):
                await asyncio.sleep(0.35)
                try:
                    values = await self.client.async_read((RELAY,))
                except TimeoutError:
                    continue
                if values.get(RELAY) == int(enabled):
                    self.async_set_updated_data({**self.data, **values})
                    return

        raise HomeAssistantError(
            translation_domain=DOMAIN, translation_key="relay_unconfirmed"
        )
