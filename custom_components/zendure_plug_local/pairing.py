"""Use Home Assistant Bluetooth to provision one explicitly selected plug."""

import asyncio
import json
import re
import secrets
import string
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from bleak import BleakClient, BleakGATTCharacteristic
from bleak_retry_connector import establish_connection
from homeassistant.components import bluetooth
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from .const import DEVICE_ID_PATTERN
from .mqtt_client import async_registration_response

COMMAND = "0000c304-0000-1000-8000-00805f9b34fb"
NOTIFY = "0000c305-0000-1000-8000-00805f9b34fb"
BROKER_PATTERN = re.compile(
    r"(?=.{1,253}$)[a-zA-Z0-9](?:[a-zA-Z0-9-]*[a-zA-Z0-9])?"
    r"(?:\.[a-zA-Z0-9](?:[a-zA-Z0-9-]*[a-zA-Z0-9])?)*"
)


class PlugPairingError(HomeAssistantError):
    """The selected device could not be identified or provisioned."""


def discovered_plugs(hass: HomeAssistant) -> dict[str, str]:
    """List connectable advertisements matching the tested plug family."""
    if bluetooth.DOMAIN not in hass.config.components:
        return {}
    return {
        info.address: f"{info.name} ({info.address})"
        for info in bluetooth.async_discovered_service_info(hass, connectable=True)
        if info.name.casefold().startswith("zenzc_")
    }


class PairingSession:
    """Read the plug's greeting and handle its provisioning acknowledgments."""

    def __init__(self, client: BleakClient) -> None:
        self.client = client
        self._messages: asyncio.Queue[dict] = asyncio.Queue()

    def receive(self, characteristic: BleakGATTCharacteristic, data: bytearray) -> None:
        """Accept JSON notifications from the provisioning characteristic."""
        try:
            message = json.loads(data.strip(b"\x00\r\n"))
        except (ValueError, TypeError):
            return
        if isinstance(message, dict):
            self._messages.put_nowait(message)

    async def async_wait_for(self, method: str) -> dict:
        """Wait for a specific notification."""
        async with asyncio.timeout(10):
            while True:
                reply = await self._messages.get()
                name = reply.get("method")
                if isinstance(name, str) and name.casefold() == method:
                    return reply

    async def async_send(self, data: dict) -> None:
        """Write one complete provisioning message."""
        payload = json.dumps(data, separators=(",", ":")).encode()
        characteristic = self.client.services.get_characteristic(COMMAND)
        if characteristic is None:
            raise PlugPairingError("Missing Zendure provisioning characteristic")
        await self.client.write_gatt_char(
            characteristic,
            payload,
            response=len(payload) > characteristic.max_write_without_response_size,
        )

    async def async_identify(self) -> str:
        """Read the MQTT device ID before sending any network settings."""
        reply = await self.async_wait_for("blespp")
        device_id = reply.get("deviceId")
        if not isinstance(device_id, str) or not DEVICE_ID_PATTERN.fullmatch(device_id):
            raise PlugPairingError("Invalid MQTT device identity")
        await self.async_send({"messageId": 1009, "method": "BLESPP_OK"})
        return device_id


@asynccontextmanager
async def async_pairing_session(
    hass: HomeAssistant, address: str
) -> AsyncIterator[PairingSession]:
    """Connect using the chosen Home Assistant adapter or Bluetooth proxy."""
    if address not in discovered_plugs(hass):
        raise PlugPairingError("Selected plug is not advertising")
    device = bluetooth.async_ble_device_from_address(hass, address, connectable=True)
    if device is None:
        raise PlugPairingError("Selected plug is not reachable")

    client = await establish_connection(BleakClient, device, device.name or address)
    try:
        session = PairingSession(client)
        await client.start_notify(NOTIFY, session.receive)
        yield session
    finally:
        await client.disconnect()


def new_pairing_token() -> str:
    """Create the token shared by Bluetooth provisioning and MQTT registration."""
    return "".join(
        secrets.choice(string.ascii_letters + string.digits) for _ in range(16)
    )


async def async_provision(
    hass: HomeAssistant,
    address: str,
    device_id: str,
    ssid: str,
    password: str,
    broker: str,
    time_zone: str,
    token: str | None = None,
) -> str | None:
    """Send the network settings and finish the plug's local registration."""
    token = token or new_pairing_token()
    async with (
        async_registration_response(hass, device_id, token) as registration,
        async_pairing_session(hass, address) as session,
    ):
        if await session.async_identify() != device_id:
            raise PlugPairingError("The plug's identity changed")

        # A Smart Plug Pro pairing trace waited about 2.5 seconds after BLESPP_OK.
        await asyncio.sleep(2.5)
        await session.async_send(
            {
                "AM": 3,
                "homeId": 64847,
                "iotUrl": broker,
                "messageId": 1002,
                "method": "token",
                "password": password,
                "ssid": ssid,
                "timeZone": time_zone,
                "token": token,
            }
        )
        reply = await session.async_wait_for("token")
        if str(reply.get("result")) != "0":
            raise PlugPairingError("The plug rejected the network settings")
        if session.client.is_connected:
            await session.async_send({"messageId": 1003, "method": "station"})
            # The app keeps the Bluetooth session open for two seconds after station.
            await asyncio.sleep(2)
    return registration.result().serial_number
