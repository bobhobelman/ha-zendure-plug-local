# Optional aMQTT enrollment extension

The extension lets Home Assistant authorize a selected Smart Plug Pro before sending its Wi-Fi settings. Use it with a dedicated aMQTT 0.12.2 broker and a DHCP reservation for each plug. A plug is matched by its MQTT client ID and reserved IPv4 address. The broker limits each plug to its own Zendure topics. Place the listener on a trusted LAN or IoT network.

1. Put `zendure_auth.py` on the broker's Python import path. Create a private directory for the files below. Put the Home Assistant MQTT password in `ha-password` and a separate monitoring password in `password`. Use the `ha-zendure` MQTT username in Home Assistant and `zendure-test` for the optional local monitor.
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

5. In Home Assistant's Bluetooth setup form, enter the plug's reserved IPv4 address. The broker opens a ten-minute admission window for that address and the ID read over Bluetooth. Home Assistant confirms enrollment once the plug returns power and relay state. The broker then saves that address and ID for future reconnects.

For an existing deployment, copy the existing plug IDs and addresses into `devices.json` before starting the extension. Keep that file with the broker's persistent data.
