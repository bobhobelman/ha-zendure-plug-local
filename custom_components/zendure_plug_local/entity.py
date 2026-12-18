"""Common Home Assistant entity metadata."""

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import PlugConfigEntry, PlugCoordinator


class PlugEntity(CoordinatorEntity[PlugCoordinator]):
    """Entity owned by a single Smart Plug Pro."""

    _attr_has_entity_name = True

    def __init__(self, entry: PlugConfigEntry, key: str) -> None:
        super().__init__(entry.runtime_data)
        self._attr_unique_id = f"{self.coordinator.client.device_id.casefold()}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, self.coordinator.client.device_id.casefold())},
            manufacturer="Zendure",
            model="Smart Plug Pro",
            name=entry.title,
        )
