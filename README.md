# Zendure Smart Plug Local

Read a Zendure Smart Plug Pro over local MQTT in Home Assistant. The integration uses Home Assistant's MQTT connection and supports one config entry per plug. It polls power, total energy, relay state, power limit, child lock, indicator light, power-on behavior, and the delayed-shutoff and charging-protection settings.

## Install from a private repository

Requires Home Assistant 2026.11 or later. Copy `custom_components/zendure_plug_local` into the `custom_components` folder of your Home Assistant configuration. Restart Home Assistant, then open **Settings → Devices & services → Add integration → Zendure Smart Plug Local**.

The repository uses the Marketplace layout. Marketplace's **Add from link** feature requires a public GitHub repository. While this repository is private, use the manual install above and copy a fresh integration folder when updating. [Home Assistant Marketplace requirements](https://www.home-assistant.io/integrations/marketplace/#custom-repositories)

## Prepare the broker

Set up Home Assistant's [MQTT integration](https://www.home-assistant.io/integrations/mqtt/) to connect to the broker that the plugs use. Each plug needs a broker listener it can reach and authenticate to. The tested firmware connected over **TLS on TCP 8883**. Configure the listener with a certificate the plug accepts and configure broker admission for the plug. Home Assistant can use its own MQTT credentials and another listener on that same broker.

The [local broker app](broker/README.md#run-the-broker-on-home-assistant-os) runs both listeners on Home Assistant OS. Plugs use TLS on port 8883. Home Assistant uses MQTT 5 over TLS on port 8884.

Permit Home Assistant to subscribe to `/1dmCR8/+/properties/read/reply` and publish to `iot/1dmCR8/+/properties/read`. If enabling the optional outlet switch, also permit publishing to `iot/1dmCR8/+/properties/write`. You can replace `+` with individual device IDs when configuring broker permissions for a known set of plugs.

## Add a plug

### Configure a plug from Home Assistant Bluetooth

1. Set up a [connectable Home Assistant Bluetooth adapter or proxy](https://www.home-assistant.io/integrations/bluetooth/).
2. Disconnect the plug's load and put only that plug into Wi-Fi setup mode. On the tested model, hold its setup button for about three seconds until the indicator blinks.
3. In **Add integration → Zendure Smart Plug Local**, select **Configure a plug over Bluetooth** and choose the plug. The flow recognizes the tested Smart Plug Pro family by its `ZenZC_` advertisement and displays the plug's MQTT identity before sending settings.
4. Confirm the prefilled broker host or IPv4 address and enter the 2.4 GHz Wi-Fi network name and password. Change the broker address if the plug uses a different address to reach it. If your broker runs the [Zendure enrollment extension](broker/README.md), enter the plug's reserved IPv4 address to grant access from Home Assistant. For other brokers, configure plug access ahead of time and leave the reserved address field empty. This replaces the selected plug's Wi-Fi and broker settings and may remove it from Zendure cloud control.
5. The flow waits for a successful MQTT read before creating the plug. If the broker read is delayed, **Verify the local MQTT connection** retries the read without resending the network settings.

The Wi-Fi password is used during provisioning and is not included in the config entry. The broker and Bluetooth infrastructure are set up separately. A remote Bluetooth proxy needs active connections and must support the GATT write length required for the Wi-Fi settings.

For a plug already in Home Assistant, choose **Reconfigure** on its integration entry to use the Bluetooth flow again. The flow verifies the existing plug's identity before sending settings and preserves its Home Assistant device and entities.

### Add a plug already on MQTT

Select **Add a plug already on MQTT** and enter its exact, case-sensitive **MQTT device ID** and a name. The ID is the one learned during Bluetooth setup and is also visible in broker connection or topic logs. The QR serial identifies the physical unit. Home Assistant checks for a live power and relay-state reply before adding the plug.

## Entities

- Power in watts and cumulative energy in watt-hours.
- Relay state, power limit, child lock, indicator light, and power-on behavior.
- Configuration controls for the indicator light, child lock, power-on behavior, power limit, delayed shutoff and duration, and charging protection with its power threshold and duration.
- An **Outlet** switch for explicit on/off commands. It is enabled by default. The integration reads back the relay after a command before updating its state.
- An **Identify** button under **Diagnostic** that pulses the indicator twice, then restores its prior setting. The outlet relay keeps its current state.

The plug is polled every 30 seconds in small batches. Home Assistant marks the plug unavailable when it stops answering measurement requests.

Open the plug's device page to find the controls under **Configuration**. Home Assistant reads each setting back from the plug before showing the change. The existing diagnostic sensors remain available for dashboards and automations.

## MQTT protocol

The tested plug probes the `1dmCR8` topic family. Request named properties using `iot/1dmCR8/<deviceId>/properties/read` and receive answers from `/1dmCR8/<deviceId>/properties/read/reply`.

```json
{"properties":["power","isSwitch","energyTotal"]}
```

The reply carries the available values under `properties`. The plug generates its own reply message ID, so the integration serializes requests per device. A reply can omit some fields. The `getAll` request returned an acknowledgment without measurement values.
