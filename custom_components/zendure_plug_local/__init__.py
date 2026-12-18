"""Set up a locally provisioned Zendure Smart Plug Pro."""

from homeassistant.components import mqtt
from homeassistant.const import CONF_DEVICE_ID, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady, HomeAssistantError
from homeassistant.helpers import entity_registry as er

from .const import CONFIG_ENTRY_MINOR_VERSION, DOMAIN
from .coordinator import PlugConfigEntry, PlugCoordinator
from .mqtt_client import PlugClient

PLATFORMS = (
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.SWITCH,
    Platform.SELECT,
    Platform.NUMBER,
    Platform.BUTTON,
)


async def async_migrate_entry(hass: HomeAssistant, entry: PlugConfigEntry) -> bool:
    """Enable the Outlet if its disabled state came from the old default."""
    if entry.version != 1:
        return False
    if entry.minor_version < CONFIG_ENTRY_MINOR_VERSION:
        registry = er.async_get(hass)
        unique_id = f"{entry.data[CONF_DEVICE_ID].casefold()}_outlet"
        entity_id = registry.async_get_entity_id(Platform.SWITCH, DOMAIN, unique_id)
        if (
            entity_id is not None
            and (outlet := registry.async_get(entity_id)) is not None
            and outlet.disabled_by == er.RegistryEntryDisabler.INTEGRATION
        ):
            registry.async_update_entity(entity_id, disabled_by=None)
        hass.config_entries.async_update_entry(
            entry, minor_version=CONFIG_ENTRY_MINOR_VERSION
        )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: PlugConfigEntry) -> bool:
    """Set up a plug once Home Assistant's MQTT client is available."""
    if not await mqtt.async_wait_for_mqtt_client(hass):
        raise ConfigEntryNotReady(
            translation_domain=DOMAIN, translation_key="mqtt_unavailable"
        )

    client = PlugClient(hass, entry.data[CONF_DEVICE_ID])
    try:
        await client.async_subscribe()
    except HomeAssistantError as error:
        raise ConfigEntryNotReady(str(error)) from error
    entry.async_on_unload(client.async_close)
    coordinator = PlugCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: PlugConfigEntry) -> bool:
    """Unload the entities and release the MQTT subscription on success."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
