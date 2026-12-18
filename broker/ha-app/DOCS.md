# Zendure Local MQTT

## Set up the broker and pair a plug

1. Install and start this app. On the first start, it creates its certificate, MQTT credentials, and broker configuration. It uses the Home Assistant host's LAN IPv4 address by default.
2. Open **Settings → Devices & services** and configure the discovered **MQTT** integration. Home Assistant fills in the connection details. If MQTT already uses another broker, Home Assistant keeps that connection. Moving an existing MQTT installation requires planning for devices that also use it.
3. Install **Zendure Smart Plug Local** and choose **Configure a plug over Bluetooth** in its setup. A connectable Bluetooth adapter or proxy is required.
4. Choose the plug and enter the name and password of its 2.4 GHz Wi-Fi network. Keep the prefilled broker address or enter a hostname the plug can resolve. The broker learns the plug's IP address during pairing.

The plugs use TLS on TCP port 8883, so that port needs to be free on the Home Assistant host and reachable from the plugs' network. Home Assistant Core connects to the app's authenticated MQTT 5 listener on loopback. Keep the host and plug IPv4 addresses stable, for example with DHCP reservations.

For multiple interfaces or a separate IoT network, set **Broker LAN address** or **Plug network** on the app's **Configuration** tab before its first start.

## Upgrade an existing installation

Update the installed app in place to keep its app data. Installations with manually prepared data continue to use their existing certificates, credentials, listener addresses, and plug registrations. The app inserts any missing registration routes into the runtime Mosquitto configuration at startup.

A newly installed repository app has its own data directory. Installing it alongside a local copy can cause a listener port conflict. Keep the current app installed when upgrading an existing deployment.
