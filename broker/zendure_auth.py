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
PAIRING_WINDOW = 600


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
        self.network = IPv4Network(settings["plug_network"])
        self.ha_password = (path.parent / "ha-password").read_text().strip()
        self.monitor_password = (path.parent / "password").read_text().strip()
        if not self.ha_password or not self.monitor_password:
            raise ValueError("MQTT service passwords must be nonempty")
        self.devices_file = path.parent / "devices.json"
        self.devices = json.loads(self.devices_file.read_text())
        self.pending = {}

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
            if enrollment[1] > now
        }

    def _plug_ip(self, key):
        self._expire_pending()
        if key in self.devices:
            return self.devices[key]
        if key in self.pending:
            return self.pending[key][0]
        return None

    async def authenticate(self, *, session):
        return self._service_role(session) is not None or (
            self._plug_ip((session.client_id or "").casefold())
            == session.remote_address
            and session.remote_address is not None
        )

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
        if self._plug_ip(device_id.casefold()) != session.remote_address:
            return False
        segments = topic.split("/", 3)
        if len(segments) != 4 or segments[1] != "1dmCR8":
            return False
        if segments[2].casefold() != device_id.casefold():
            return False
        return segments[0] == ("" if action == Action.PUBLISH else "iot")

    async def on_broker_message_broadcast(self, *, client_id, message):
        """Handle a broker-authorized management request after publish filtering."""
        if message.topic != REQUEST or message.publish_packet.retain_flag:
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
            device_id = request["device_id"]
            ip = IPv4Address(request["ip"])
            if not REQUEST_ID.fullmatch(request_id) or not DEVICE_ID.fullmatch(
                device_id
            ):
                return
        except (KeyError, TypeError, ValueError):
            return
        if (
            ip in self.network
            and ip not in (self.network.network_address, self.network.broadcast_address)
            and str(ip) not in (self.admin_ip, self.monitor_ip)
        ):
            try:
                ok = self._enroll(operation, device_id.casefold(), str(ip))
            except OSError:
                self.context.logger.exception(
                    "Could not save the Zendure device allowlist"
                )
                ok = False
        else:
            ok = False
        await self.context.broadcast_message(
            REPLY + request_id, json.dumps({"ok": ok}).encode(), qos=0
        )

    def _enroll(self, operation, device, ip):
        self._expire_pending()
        if device in self.devices:
            return self.devices[device] == ip
        if operation == "reserve":
            if ip in self.devices.values() or any(
                item[0] == ip and key != device for key, item in self.pending.items()
            ):
                return False
            if device in self.pending and self.pending[device][0] != ip:
                return False
            self.pending[device] = (ip, time.monotonic() + PAIRING_WINDOW)
            return True
        if operation != "confirm" or self._plug_ip(device) != ip:
            return False
        devices = self.devices | {device: ip}
        temporary = self.devices_file.with_suffix(".tmp")
        temporary.write_text(json.dumps(devices) + "\n")
        temporary.replace(self.devices_file)
        self.devices = devices
        self.pending.pop(device, None)
        return True
