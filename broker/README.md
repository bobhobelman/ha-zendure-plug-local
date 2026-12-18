# Optional aMQTT enrollment extension

The extension lets Home Assistant authorize a selected Smart Plug Pro before sending its Wi-Fi settings. Use it with a dedicated aMQTT 0.12.2 broker on a trusted LAN or IoT network. The broker learns the plug's IPv4 address when it presents the current Bluetooth pairing token. It remembers that address and limits access to the plug's own topics.

1. Put [`zendure_auth.py`](ha-app/zendure_auth.py) on the broker's Python import path. Create a private directory for the files below. Put the Home Assistant MQTT password in `ha-password` and a separate monitoring password in `password`. Use the `ha-zendure` MQTT username in Home Assistant and `zendure-test` for the optional local monitor.
2. Create `settings.json` with the Home Assistant source IP, broker or monitoring workstation source IP, and plug subnet. Adjust the addresses below for your network.

   ```json
   {
     "home_assistant_ip": "192.168.10.2",
     "monitor_ip": "192.168.10.3",
     "plug_network": "192.168.10.0/24"
   }
   ```

3. In the same directory, create `devices.json` with `{}` or an object mapping existing lowercase MQTT device IDs to reserved IPv4 addresses. The broker service must be able to update this file.
4. Configure the broker's TLS listener on TCP 8883, using a certificate trusted by Home Assistant and accepted by the plug. Enable the plugin in the broker configuration under `plugins` with the absolute path to the settings file.

   ```yaml
   plugins:
     zendure_auth.ZendureAuth:
       settings: /path/to/private/settings.json
   ```

5. In Home Assistant's Bluetooth setup form, leave the address blank for automatic enrollment. The broker opens a ten-minute admission window for the ID read over Bluetooth, and verifies the pairing token before allowing normal traffic. Enter a reserved address if you prefer to authorize a specific address ahead of time. Home Assistant confirms enrollment once the plug returns power and relay state. Keep the assigned IP stable for future reconnects, for example with a DHCP reservation.

For an existing deployment, copy the existing plug IDs and addresses into `devices.json` before starting the extension. Keep that file with the broker's persistent data.

## Install from a local checkout

1. Copy the full [ha-app](ha-app/) directory to the Home Assistant OS local apps folder as `zendure_mqtt`.
2. Reload the app store, then install and start **Zendure Local MQTT** under **Local apps**.
3. Accept the discovered **MQTT** integration under **Settings → Devices & services**. Continue with the [app documentation](ha-app/DOCS.md).

A new installation generates its configuration and credentials at first start. If the app already has a manually prepared data directory, it uses those files. Back up the data directory when moving between app installations. The app adds missing registration routes at startup. A separately managed Mosquitto bridge needs the registration routes from the [example](ha-app/mosquitto.conf.example).

## Use your own MQTT broker

Configure Home Assistant's [MQTT integration](https://www.home-assistant.io/integrations/mqtt/) to connect to the broker that the plugs use. The tested firmware connects over TLS on TCP 8883. Configure the listener with a certificate the plug accepts and authorize the device before pairing, or use the enrollment extension above.

Permit Home Assistant to subscribe to `/1dmCR8/+/register` and `/1dmCR8/+/properties/read/reply` and publish to `iot/1dmCR8/+/register/replay` and `iot/1dmCR8/+/properties/read`. For the outlet and settings controls, also permit publishing to `iot/1dmCR8/+/properties/write`. You can replace `+` with individual device IDs when configuring broker permissions for a known set of plugs.
