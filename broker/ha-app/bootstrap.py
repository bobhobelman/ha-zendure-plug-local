"""Initialize persistent broker data and announce the managed MQTT listener."""

import json
import os
import secrets
import socket
import subprocess
import sys
import time
from ipaddress import IPv4Address, IPv4Interface, IPv4Network
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import ProxyHandler, Request, build_opener

HA_HOST = "127.0.0.1"
HA_PORT = 18884
HA_USER = "ha-zendure"
FILES = (
    "broker.yml",
    "mosquitto.conf",
    "settings.json",
    "devices.json",
    "tls.crt",
    "tls.key",
    "ca.pem",
    "ha-password",
    "password",
    "mosquitto-passwords",
)
TEMPLATES = Path(__file__).parent


def network_settings(options):
    """Use the host's default IPv4 route or an explicitly selected address."""
    selected = options.get("lan_address")
    command = ["ip", "-j", "-4", "addr", "show"]
    if not selected:
        # A route lookup performs no network I/O.
        routes = json.loads(
            subprocess.check_output(["ip", "-j", "-4", "route", "get", "192.0.2.1"])
        )
        route = routes[0]
        selected = route.get("prefsrc")
        command.extend(["dev", route["dev"]])
    if not selected or IPv4Address(selected).is_loopback:
        raise ValueError("Choose the Home Assistant host's LAN IPv4 address.")
    for adapter in json.loads(subprocess.check_output(command)):
        for address in adapter.get("addr_info", []):
            if address.get("local") == selected:
                interface = IPv4Interface(f"{selected}/{address['prefixlen']}")
                network = options.get("plug_network") or str(interface.network)
                return str(interface.ip), str(IPv4Network(network))
    raise ValueError("The chosen LAN address is not assigned to this host.")


def create_certificate(stage, address):
    """Generate an install-specific CA and IP certificate."""
    extensions = stage / "tls.ext"
    extensions.write_text(f"subjectAltName=IP:{address}\nextendedKeyUsage=serverAuth\n")
    commands = (
        [
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-days",
            "4380",
            "-subj",
            "/CN=Zendure Local MQTT CA",
            "-keyout",
            "ca.key",
            "-out",
            "ca.pem",
            "-addext",
            "basicConstraints=critical,CA:TRUE",
            "-addext",
            "keyUsage=critical,keyCertSign,cRLSign",
        ],
        [
            "req",
            "-new",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-subj",
            "/CN=Zendure Local MQTT",
            "-keyout",
            "tls.key",
            "-out",
            "tls.csr",
        ],
        [
            "x509",
            "-req",
            "-in",
            "tls.csr",
            "-CA",
            "ca.pem",
            "-CAkey",
            "ca.key",
            "-set_serial",
            f"0x{secrets.token_hex(16)}",
            "-days",
            "3650",
            "-extfile",
            "tls.ext",
            "-out",
            "tls.crt",
        ],
    )
    for command in commands:
        subprocess.run(
            ["openssl", *command], cwd=stage, check=True, capture_output=True
        )
    for name in ("ca.key", "tls.csr", "tls.ext"):
        (stage / name).unlink()


def ensure_data(data):
    """Reuse complete data or initialize a fresh installation atomically."""
    managed = data / "managed"
    if managed.exists() or any((data / name).exists() for name in FILES):
        active = managed if managed.exists() else data
        missing = [name for name in FILES if not (active / name).is_file()]
        if missing:
            raise ValueError(
                f"Incomplete broker data in {active}. Missing: {', '.join(missing)}"
            )
        return active

    options_file = data / "options.json"
    options = json.loads(options_file.read_text()) if options_file.exists() else {}
    address, network = network_settings(options)

    with TemporaryDirectory(dir=data) as temporary:
        stage = Path(temporary)
        create_certificate(stage, address)
        ha_password = secrets.token_urlsafe(32)
        (stage / "ha-password").write_text(f"{ha_password}\n")
        (stage / "password").write_text(f"{secrets.token_urlsafe(32)}\n")
        passwords = stage / "mosquitto-passwords"
        passwords.write_text(f"{HA_USER}:{ha_password}\n")
        subprocess.run(
            ["mosquitto_passwd", "-U", passwords], check=True, capture_output=True
        )
        settings = {
            "home_assistant_ip": address,
            "monitor_ip": None,
            "plug_network": network,
            "broker_host": address,
        }
        (stage / "settings.json").write_text(json.dumps(settings) + "\n")
        (stage / "devices.json").write_text("{}\n")
        broker = (TEMPLATES / "broker.yml.example").read_text()
        broker = broker.replace("/data/", f"{managed}/").replace(
            "192.168.10.2", address
        )
        (stage / "broker.yml").write_text(broker)
        mosquitto = (TEMPLATES / "mosquitto.conf.example").read_text()
        _, common = mosquitto.split("allow_anonymous", 1)
        (stage / "mosquitto.conf").write_text(
            f"listener {HA_PORT} {HA_HOST}\nallow_anonymous"
            + common.replace("192.168.10.2", address)
        )
        stage.rename(managed)
    return managed


def announce(data):
    """Send credentials to the local Supervisor once the MQTT socket is ready."""
    token = os.environ.get("SUPERVISOR_TOKEN")
    if not token:
        return
    config = {
        "host": HA_HOST,
        "port": HA_PORT,
        "ssl": False,
        "username": HA_USER,
        "password": (data / "ha-password").read_text().strip(),
    }
    request = Request(
        "http://supervisor/discovery",
        data=json.dumps({"service": "mqtt", "config": config}).encode(),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
    )
    opener = build_opener(ProxyHandler({}))
    for _ in range(12):
        try:
            with socket.create_connection((HA_HOST, HA_PORT), timeout=1):
                pass
            with opener.open(request, timeout=5) as response:
                if json.load(response)["result"] == "ok":
                    print("Home Assistant MQTT discovery sent.", flush=True)
                    return
        except (OSError, ValueError, KeyError):
            pass
        time.sleep(5)
    print(
        "Could not announce MQTT to Supervisor. Check app logs and restart the app.",
        file=sys.stderr,
    )


def wait_for_plug_listener(data):
    """Wait for aMQTT to bind before starting the Mosquitto bridge."""
    host = json.loads((data / "settings.json").read_text())["broker_host"]
    for _ in range(50):
        try:
            with socket.create_connection((host, 8883), timeout=0.2):
                return
        except OSError:
            time.sleep(0.2)
    raise OSError("The plug listener did not start on TCP port 8883.")


if __name__ == "__main__":
    os.umask(0o077)
    try:
        if len(sys.argv) == 1:
            print(ensure_data(Path("/data")))
        elif sys.argv[1] == "wait":
            wait_for_plug_listener(Path(sys.argv[2]))
        elif sys.argv[1] == "announce":
            announce(Path(sys.argv[2]))
    except (
        OSError,
        ValueError,
        KeyError,
        IndexError,
        subprocess.CalledProcessError,
    ) as error:
        print(f"Cannot start Zendure Local MQTT. {error}", file=sys.stderr)
        sys.exit(1)
