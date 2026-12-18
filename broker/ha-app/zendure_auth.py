"""Authenticate local Smart Plugs and let Home Assistant enroll an IP and ID."""

import hmac
import json
import re
import time
from dataclasses import dataclass
from ipaddress import IPv4Address, IPv4Network
from pathlib import Path

from amqtt.contexts import Action
from amqtt.plugins.base import BaseAuthPlugin, BaseTopicPlugin

REQUEST = "zendure-local/enrollment/request"
REPLY = "zendure-local/enrollment/reply/"
DEVICE_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
REQUEST_ID = re.compile(r"[0-9a-f]{32}")
PAIRING_TOKEN = re.compile(r"[A-Za-z0-9]{16}")
PAIRING_WINDOW = 600


@dataclass
class Enrollment:
    address: str | None
    deadline: float
    token: str | None = None
    verified: bool = False


class ZendureAuth(BaseAuthPlugin, BaseTopicPlugin):
    """Keep plug access scoped to its LAN address and own topics."""

    @dataclass
    class Config:
        settings: str

    def __init__(self, context):
        super().__init__(context)
        path = Path(self.config.settings)
        settings = json.loads(path.read_text())
        self.admin_ip = settings["home_assistant_ip"]
        self.monitor_ip = settings["monitor_ip"]
        self.broker_host = settings.get("broker_host")
        self.network = IPv4Network(settings["plug_network"])
        self.ha_password = (path.parent / "ha-password").read_text().strip()
        self.monitor_password = (path.parent / "password").read_text().strip()
        if not self.ha_password or not self.monitor_password:
            raise ValueError("MQTT service passwords must be nonempty")
        self.devices_file = path.parent / "devices.json"
        self.devices = json.loads(self.devices_file.read_text())
        self.pending: dict[str, Enrollment] = {}

    def _service_role(self, session):
        password = (session.password or "").encode()
        if session.remote_address == self.admin_ip and session.username == "ha-zendure":
            return (
                "ha"
                if hmac.compare_digest(password, self.ha_password.encode())
                else None
            )
        if (
            session.remote_address == self.monitor_ip
            and session.username == "zendure-test"
        ):
            return (
                "monitor"
                if hmac.compare_digest(password, self.monitor_password.encode())
                else None
            )
        return None

    def _expire_pending(self):
        now = time.monotonic()
        self.pending = {
            device: enrollment
            for device, enrollment in self.pending.items()
            if enrollment.deadline > now
        }

    def _available_address(self, device: str, address: str | None) -> bool:
        try:
            ip = IPv4Address(address)
        except ValueError:
            return False
        return (
            ip in self.network
            and ip not in (self.network.network_address, self.network.broadcast_address)
            and address not in (self.admin_ip, self.monitor_ip)
            and all(
                key == device or value != address for key, value in self.devices.items()
            )
            and all(
                key == device or item.address != address
                for key, item in self.pending.items()
            )
        )

    async def authenticate(self, *, session):
        if self._service_role(session) is not None:
            return True
        self._expire_pending()
        device = (session.client_id or "").casefold()
        address = session.remote_address
        if address is None:
            return False
        if self.devices.get(device) == address:
            return True
        enrollment = self.pending.get(device)
        if enrollment is None:
            return False
        if enrollment.address is None and self._available_address(device, address):
            # Keep the first candidate on probation until it proves the pairing token.
            enrollment.address = address
        return enrollment.address == address

    async def topic_filtering(self, *, session, topic, action):
        role = self._service_role(session)
        if topic.startswith("zendure-local/enrollment/"):
            if role != "ha":
                return False
            if action == Action.PUBLISH:
                return topic == REQUEST
            return (action == Action.SUBSCRIBE and topic == REPLY + "+") or (
                topic.startswith(REPLY)
                and REQUEST_ID.fullmatch(topic[len(REPLY) :]) is not None
            )
        if role:
            return True

        device_id = session.client_id or ""
        device = device_id.casefold()
        segments = topic.split("/", 3)
        if len(segments) != 4 or segments[1] != "1dmCR8":
            return False
        if segments[2].casefold() != device_id.casefold():
            return False
        if segments[0] != ("" if action == Action.PUBLISH else "iot"):
            return False
        self._expire_pending()
        address = session.remote_address
        if address is None:
            return False
        if self.devices.get(device) == address:
            return True
        enrollment = self.pending.get(device)
        if enrollment is None or enrollment.address != address:
            return False
        if enrollment.verified:
            return True
        return segments[3] == ("register" if action == Action.PUBLISH else "#")

    def _verify_registration(self, client_id: str, message) -> None:
        device = client_id.casefold()
        self._expire_pending()
        enrollment = self.pending.get(device)
        if (
            enrollment is None
            or enrollment.verified
            or enrollment.token is None
            or len(message.data) > 1024
        ):
            return
        session = self.context.get_session(client_id)
        if session is None or (address := session.remote_address) is None:
            return
        if address != enrollment.address and (
            enrollment.address is not None or self.devices.get(device) != address
        ):
            return
        try:
            payload = json.loads(message.data)
            received_token = payload["params"]["token"]
            if (
                payload["deviceId"] == client_id
                and type(payload["messageId"]) is int
                and isinstance(received_token, str)
                and PAIRING_TOKEN.fullmatch(received_token)
                and hmac.compare_digest(received_token, enrollment.token)
            ):
                enrollment.address = address
                enrollment.verified = True
        except (KeyError, TypeError, ValueError):
            return

    async def on_broker_message_broadcast(self, *, client_id, message):
        """Handle a broker-authorized management request after publish filtering."""
        if message.publish_packet is None or message.publish_packet.retain_flag:
            return
        if message.topic == f"/1dmCR8/{client_id}/register":
            self._verify_registration(client_id, message)
            return
        if message.topic != REQUEST:
            return
        session = self.context.get_session(client_id)
        if (
            session is None
            or self._service_role(session) != "ha"
            or len(message.data) > 1024
        ):
            return
        try:
            request = json.loads(message.data)
            operation = request["operation"]
            request_id = request["request_id"]
            if not REQUEST_ID.fullmatch(request_id):
                return
            if operation == "info":
                reply = {"ok": bool(self.broker_host), "broker": self.broker_host}
            else:
                device_id = request["device_id"]
                if not DEVICE_ID.fullmatch(device_id):
                    return
                ip = str(IPv4Address(request["ip"])) if request.get("ip") else None
                reply = {
                    "ok": self._enroll(
                        operation, device_id.casefold(), ip, request.get("token")
                    )
                }
        except (KeyError, TypeError, ValueError):
            return
        except OSError:
            self.context.logger.exception("Could not save the Zendure device allowlist")
            reply = {"ok": False}
        await self.context.broadcast_message(
            REPLY + request_id, json.dumps(reply).encode(), qos=0
        )

    def _enroll(self, operation, device, ip, token=None):
        self._expire_pending()
        enrollment = self.pending.get(device)
        if operation == "prepare":
            if not isinstance(token, str) or not PAIRING_TOKEN.fullmatch(token):
                return False
            self.pending[device] = Enrollment(
                None, time.monotonic() + PAIRING_WINDOW, token
            )
            return True
        if operation == "reserve":
            if device in self.devices:
                return self.devices[device] == ip
            if not self._available_address(device, ip):
                return False
            if enrollment is not None and enrollment.address not in (None, ip):
                return False
            self.pending[device] = Enrollment(
                ip, time.monotonic() + PAIRING_WINDOW, verified=True
            )
            return True
        if operation != "confirm":
            return False
        if token is not None:
            if (
                not isinstance(token, str)
                or not PAIRING_TOKEN.fullmatch(token)
                or enrollment is None
                or enrollment.token is None
                or not hmac.compare_digest(enrollment.token, token)
                or not enrollment.verified
                or (ip is not None and ip != enrollment.address)
            ):
                return False
            ip = enrollment.address
        if ip is None:
            return False
        if self.devices.get(device) == ip:
            return True
        if (
            enrollment is None
            or not enrollment.verified
            or enrollment.address != ip
            or enrollment.token != token
        ):
            return False
        devices = self.devices | {device: ip}
        temporary = self.devices_file.with_suffix(".tmp")
        temporary.write_text(json.dumps(devices) + "\n")
        temporary.replace(self.devices_file)
        self.devices = devices
        # Keep a verified automatic enrollment until its deadline so HA can retry
        # confirmation if the MQTT reply is lost.
        if token is None:
            self.pending.pop(device, None)
        return True
