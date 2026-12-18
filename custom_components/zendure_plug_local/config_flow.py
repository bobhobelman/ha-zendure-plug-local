"""Add an existing MQTT plug or configure a selected plug over Bluetooth."""

import asyncio
import re
from datetime import datetime
from importlib import import_module
from ipaddress import IPv4Address
from typing import Any
from zoneinfo import ZoneInfo

import probatio
from bleak.exc import BleakError
from homeassistant import config_entries
from homeassistant.components import mqtt
from homeassistant.const import CONF_DEVICE_ID, CONF_NAME
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.selector import (
    SelectSelector,
    SelectSelectorConfig,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .const import (
    CONFIG_ENTRY_MINOR_VERSION,
    DEVICE_ID_PATTERN,
    DOMAIN,
    MEASUREMENT_FIELDS,
    POWER,
    RELAY,
)
from .mqtt_client import (
    PlugClient,
    RegistrationError,
    async_broker_address,
    async_enroll,
)

DEFAULT_NAME = "Zendure Smart Plug Pro"
SERIAL_SUFFIX = re.compile(r"[0-9]{6}\Z")


def _default_pairing_name(serial_number: str | None) -> str:
    if serial_number and (suffix := SERIAL_SUFFIX.search(serial_number.strip())):
        return f"{DEFAULT_NAME} {suffix.group()}"
    return DEFAULT_NAME


class ZendurePlugConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Add one plug per config entry."""

    VERSION = 1
    MINOR_VERSION = CONFIG_ENTRY_MINOR_VERSION

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Choose how to connect the plug."""
        return self.async_show_menu(
            step_id="user", menu_options=["mqtt_device", "pairing_device"]
        )

    async def async_step_mqtt_device(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Add a plug that already connects to the configured MQTT broker."""
        errors: dict[str, str] = {}
        if user_input is not None:
            device_id = user_input[CONF_DEVICE_ID].strip()
            if not DEVICE_ID_PATTERN.fullmatch(device_id):
                errors[CONF_DEVICE_ID] = "invalid_device_id"
            else:
                await self.async_set_unique_id(device_id.casefold())
                self._abort_if_unique_id_configured()
                if error := await self._async_check_mqtt(device_id):
                    errors["base"] = error
                else:
                    return self._create_plug(device_id, user_input[CONF_NAME])

        return self.async_show_form(
            step_id="mqtt_device",
            data_schema=self.add_suggested_values_to_schema(
                probatio.Schema(
                    {
                        probatio.Required(CONF_DEVICE_ID): TextSelector(),
                        probatio.Required(
                            CONF_NAME, default=DEFAULT_NAME
                        ): TextSelector(),
                    }
                ),
                user_input,
            ),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Move an already configured plug to updated Wi-Fi or broker settings."""
        return await self.async_step_pairing_device()

    async def async_step_pairing_device(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Identify a selected nearby plug before asking for Wi-Fi credentials."""
        if "bluetooth" not in self.hass.config.components:
            return self.async_abort(reason="bluetooth_unavailable")

        self._pairing = await self.hass.async_add_import_executor_job(
            import_module, ".pairing", __package__
        )
        candidates = self._pairing.discovered_plugs(self.hass)
        errors: dict[str, str] = {}
        if user_input and (address := user_input["address"]):
            if address not in candidates:
                errors["base"] = "bluetooth_disappeared"
            else:
                try:
                    async with self._pairing.async_pairing_session(
                        self.hass, address
                    ) as session:
                        device_id = await session.async_identify()
                except (BleakError, HomeAssistantError, OSError, TimeoutError):
                    errors["base"] = "bluetooth_disappeared"
                else:
                    if self.source == config_entries.SOURCE_RECONFIGURE:
                        if (
                            device_id
                            != self._get_reconfigure_entry().data[CONF_DEVICE_ID]
                        ):
                            errors["base"] = "wrong_plug"
                    else:
                        await self.async_set_unique_id(device_id.casefold())
                        self._abort_if_unique_id_configured()
                    if not errors:
                        self._pairing_address = address
                        self._pairing_id = device_id
                        return await self.async_step_pairing_network()

        schema = {}
        if candidates:
            schema[probatio.Required("address")] = SelectSelector(
                SelectSelectorConfig(
                    options=[
                        {"value": address, "label": label}
                        for address, label in sorted(candidates.items())
                    ]
                )
            )
        return self.async_show_form(
            step_id="pairing_device",
            data_schema=probatio.Schema(schema),
            errors=errors,
            description_placeholders={
                "device_count": str(len(candidates)),
            },
        )

    async def async_step_pairing_network(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Set the plug's Wi-Fi and broker address, then confirm via MQTT."""
        errors: dict[str, str] = {}
        if user_input is not None:
            broker = user_input["broker"].strip()
            ip = user_input.get("plug_ip", "").strip()
            try:
                ip = str(IPv4Address(ip)) if ip else ""
            except ValueError:
                errors["plug_ip"] = "invalid_plug_ip"
            if not self._pairing.BROKER_PATTERN.fullmatch(broker):
                errors["broker"] = "invalid_broker"
            if not errors and not await self._async_mqtt_available():
                errors["base"] = "mqtt_unavailable"
            if not errors and ip and not await self._async_enroll("reserve", ip):
                errors["base"] = "enrollment_failed"
            token = self._pairing.new_pairing_token()
            enrollment_token = None
            if not errors and not ip:
                try:
                    accepted = await async_enroll(
                        self.hass, "prepare", self._pairing_id, token=token, timeout=3
                    )
                except HomeAssistantError:
                    # Standalone brokers can authorize the plug themselves.
                    pass
                else:
                    if accepted:
                        enrollment_token = token
                    else:
                        errors["base"] = "enrollment_failed"
            if not errors:
                offset = datetime.now(
                    ZoneInfo(str(self.hass.config.time_zone))
                ).strftime("%z")
                time_zone = f"GMT{offset[:3]}:{offset[3:]}"
                try:
                    serial_number = await self._pairing.async_provision(
                        self.hass,
                        self._pairing_address,
                        self._pairing_id,
                        user_input["ssid"],
                        user_input.get("wifi_password", ""),
                        broker,
                        time_zone,
                        token,
                    )
                except RegistrationError:
                    errors["base"] = "registration_failed"
                except (BleakError, HomeAssistantError, OSError, TimeoutError):
                    errors["base"] = "provisioning_failed"
                else:
                    self._pairing_name = _default_pairing_name(serial_number)
                    self._pairing_ip = ip
                    self._pairing_enrollment_token = enrollment_token
                    return await self.async_step_verify_pairing()

        mqtt_broker = (
            broker if user_input is not None else await self._async_default_broker()
        )
        schema = {
            probatio.Required("broker", default=mqtt_broker): TextSelector(),
            probatio.Optional("plug_ip"): TextSelector(),
            probatio.Required("ssid"): TextSelector(),
            probatio.Optional(probatio.Secret("wifi_password")): TextSelector(
                TextSelectorConfig(type=TextSelectorType.PASSWORD)
            ),
        }
        return self.async_show_form(
            step_id="pairing_network",
            data_schema=probatio.Schema(schema),
            errors=errors,
            description_placeholders={"device_id": self._pairing_id},
        )

    async def _async_default_broker(self) -> str:
        """Find an address that the plug can reach."""
        for entry in self.hass.config_entries.async_entries(mqtt.DOMAIN):
            address = entry.data.get("broker")
            if not isinstance(address, str):
                continue
            if address in ("127.0.0.1", "localhost"):
                if (
                    entry.state is config_entries.ConfigEntryState.LOADED
                    and await self._async_mqtt_available()
                ):
                    return await async_broker_address(self.hass)
                return ""
            if address.startswith("127.") or address == "0.0.0.0":
                continue
            if "." in address and self._pairing.BROKER_PATTERN.fullmatch(address):
                return address
        return ""

    async def async_step_verify_pairing(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Wait for Wi-Fi association and confirm the plug's first reply."""
        ip = self._pairing_ip
        if (
            ip
            and user_input is not None
            and not await self._async_enroll("reserve", ip)
        ):
            error = "enrollment_failed"
        else:
            error = await self._async_check_mqtt(self._pairing_id, attempts=8)
            token = self._pairing_enrollment_token
            if (
                error is None
                and (ip or token)
                and not await self._async_enroll("confirm", ip, token=token)
            ):
                error = "enrollment_failed"
        if error is None:
            if self.source == config_entries.SOURCE_RECONFIGURE:
                return self.async_update_reload_and_abort(self._get_reconfigure_entry())
            return await self.async_step_pairing_name()
        return self.async_show_form(
            step_id="verify_pairing",
            errors={"base": error},
            description_placeholders={"device_id": self._pairing_id},
        )

    async def _async_enroll(
        self, operation: str, ip: str, *, token: str | None = None
    ) -> bool:
        try:
            return await async_enroll(
                self.hass, operation, self._pairing_id, ip, token=token
            )
        except HomeAssistantError:
            return False

    async def async_step_pairing_name(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Show the serial-based name before creating the plug."""
        if user_input is not None:
            name = user_input[CONF_NAME].strip() or self._pairing_name
            return self._create_plug(self._pairing_id, name)
        return self.async_show_form(
            step_id="pairing_name",
            data_schema=probatio.Schema(
                {
                    probatio.Required(
                        CONF_NAME, default=self._pairing_name
                    ): TextSelector()
                }
            ),
        )

    async def _async_mqtt_available(self) -> bool:
        return await mqtt.async_wait_for_mqtt_client(self.hass) and mqtt.is_connected(
            self.hass
        )

    async def _async_check_mqtt(
        self, device_id: str, *, attempts: int = 2
    ) -> str | None:
        if not await self._async_mqtt_available():
            return "mqtt_unavailable"

        client = PlugClient(self.hass, device_id)
        try:
            await client.async_subscribe()
            for attempt in range(attempts):
                try:
                    values = await client.async_read(MEASUREMENT_FIELDS)
                except TimeoutError:
                    if attempt + 1 < attempts:
                        await asyncio.sleep(0.5)
                else:
                    if POWER in values and values.get(RELAY) in (0, 1):
                        return None
                    return "invalid_response"
        except HomeAssistantError:
            return "cannot_connect"
        finally:
            client.async_close()
        return "cannot_connect"

    def _create_plug(
        self, device_id: str, name: str
    ) -> config_entries.ConfigFlowResult:
        return self.async_create_entry(
            title=name.strip() or DEFAULT_NAME, data={CONF_DEVICE_ID: device_id}
        )
