"""Exchange device-specific messages over Home Assistant's MQTT connection."""

import asyncio
import json
import math
import time
from collections.abc import Callable

from homeassistant.components import mqtt
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError

from .const import PRODUCT_KEY, RELAY

type PlugValues = dict[str, int | float]


class PlugClient:
    """Read fresh values and issue explicit relay commands for one plug."""

    def __init__(self, hass: HomeAssistant, device_id: str) -> None:
        self.hass = hass
        self.device_id = device_id
        self._command_prefix = f"iot/{PRODUCT_KEY}/{device_id}/properties"
        self._reply_topic = f"/{PRODUCT_KEY}/{device_id}/properties/read/reply"
        self._unsubscribe: Callable[[], None] | None = None
        self._response: asyncio.Future[PlugValues] | None = None
        self._requested: tuple[str, ...] = ()
        self._read_lock = asyncio.Lock()

    async def async_subscribe(self) -> None:
        """Listen for this plug's read replies."""
        self._unsubscribe = await mqtt.async_subscribe(
            self.hass, self._reply_topic, self._async_reply, qos=0
        )

    @callback
    def async_close(self) -> None:
        """Release the subscription."""
        if self._unsubscribe is not None:
            self._unsubscribe()
            self._unsubscribe = None

    @callback
    def _async_reply(self, message: mqtt.ReceiveMessage) -> None:
        response = self._response
        if response is None or response.done() or message.retain:
            return

        try:
            payload = json.loads(message.payload)
        except (ValueError, TypeError):
            return
        if not isinstance(payload, dict) or payload.get("success") != 1:
            return
        if payload.get("deviceId") != self.device_id:
            return

        properties = payload.get("properties")
        if not isinstance(properties, dict):
            return

        values = {
            field: value
            for field in self._requested
            if type(value := properties.get(field)) is int
            or (type(value) is float and math.isfinite(value))
        }
        if values:
            response.set_result(values)

    async def async_read(self, fields: tuple[str, ...]) -> PlugValues:
        """Read a small batch, serializing requests because reply IDs differ."""
        async with self._read_lock:
            if not mqtt.is_connected(self.hass):
                raise HomeAssistantError("MQTT is disconnected")

            self._requested = fields
            self._response = asyncio.get_running_loop().create_future()
            try:
                async with asyncio.timeout(2):
                    await mqtt.async_publish(
                        self.hass,
                        f"{self._command_prefix}/read",
                        json.dumps({"properties": fields}),
                        qos=0,
                        retain=False,
                    )
                    return await self._response
            finally:
                self._response = None
                self._requested = ()

    async def async_set_relay(self, enabled: bool) -> None:
        """Send an on or off command without retaining it on the broker."""
        if not mqtt.is_connected(self.hass):
            raise HomeAssistantError("MQTT is disconnected")

        now = time.time()
        payload = {
            "timestamp": int(now),
            "messageId": int(now * 1000) % 2_147_483_647,
            "deviceId": self.device_id,
            "properties": {RELAY: int(enabled)},
        }
        await mqtt.async_publish(
            self.hass,
            f"{self._command_prefix}/write",
            json.dumps(payload),
            qos=0,
            retain=False,
        )
