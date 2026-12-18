# Zendure Smart Plug Local

Read a Zendure Smart Plug Pro over local MQTT in Home Assistant. The integration uses Home Assistant's MQTT connection and supports one config entry per plug. It polls power, total energy, relay state, power limit, child lock, indicator light, power-on behavior, and the delayed-shutoff and charging-protection settings.

## Install the integration

Requires Home Assistant 2026.11 or later.

1. In Home Assistant, go to **Settings → Marketplace → Add from link**.
2. Enter `bobhobelman/ha-zendure-plug-local` and select **Add**. Connect GitHub if prompted. [Home Assistant Marketplace instructions](https://www.home-assistant.io/integrations/marketplace/#custom-repositories)
3. Open **Zendure Smart Plug Local**, select **Install**, and follow the setup prompts.

For manual installation, download the [latest release](https://github.com/bobhobelman/ha-zendure-plug-local/releases/latest) and copy `custom_components/zendure_plug_local` into your Home Assistant configuration's `custom_components` directory. Restart Home Assistant and add the integration under **Settings → Devices & services**.

## Install the broker app on Home Assistant OS

1. Add this repository in **Settings → Apps → Install app → Repositories**, then install and start **Zendure Local MQTT**. When the repository is accessible to Supervisor, you can also use [Add the app repository to Home Assistant](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fbobhobelman%2Fha-zendure-plug-local). For a private checkout, [install the app locally](broker/README.md#install-from-a-local-checkout).
2. In **Settings → Devices & services**, accept the discovered **MQTT** integration. The app generates the TLS certificate, MQTT credentials, and broker configuration at first start. If you already use MQTT with another broker, Home Assistant keeps that connection.
3. Install **Zendure Smart Plug Local** and follow the pairing steps below. The Bluetooth setup form gets the plug-facing LAN address from the broker app.

See the [app documentation](broker/ha-app/DOCS.md) for network requirements and existing installations. If you run a separate broker, use the [standalone broker instructions](broker/README.md).

## Add a plug

### Configure a plug from Home Assistant Bluetooth

1. Set up a [connectable Home Assistant Bluetooth adapter or proxy](https://www.home-assistant.io/integrations/bluetooth/).
2. Disconnect the plug's load and put only that plug into Wi-Fi setup mode. On the tested model, hold its setup button for about three seconds until the indicator blinks.
3. In **Add integration → Zendure Smart Plug Local**, select **Configure a plug over Bluetooth** and choose the plug. The flow recognizes the tested Smart Plug Pro family by its `ZenZC_` advertisement and displays the plug's MQTT identity before sending settings.
4. Keep the prefilled broker address or enter a hostname the plug can resolve on its Wi-Fi network. Enter your 2.4 GHz Wi-Fi network name and password. The [Zendure Local MQTT broker](broker/README.md) learns the plug's IPv4 address during registration. For other brokers, configure plug access before pairing. This replaces the selected plug's Wi-Fi and broker settings and may remove it from Zendure cloud control.
5. Home Assistant answers the plug's MQTT registration request once and checks that the plug responds. If the broker read is delayed, **Verify the local MQTT connection** retries the read without resending the network settings.
6. Confirm or edit the suggested plug name. The suggestion includes the last six digits of the serial number reported during registration.

The Wi-Fi password is used during provisioning and is not included in the config entry. A remote Bluetooth proxy needs active connections and must support the GATT write length required for the Wi-Fi settings.

The Zendure Local MQTT app sets up the registration routes between its listeners. If you use your own bridge, forward `/1dmCR8/+/register` toward Home Assistant and `iot/1dmCR8/+/register/replay` toward the plugs. The registration response belongs to the current pairing and is published with MQTT retain disabled.

For a plug already in Home Assistant, choose **Reconfigure** on its integration entry to use the Bluetooth flow again. The flow verifies the existing plug's identity before sending settings and preserves its Home Assistant device and entities.

### Add a plug already on MQTT

Select **Add a plug already on MQTT** and enter its exact, case-sensitive **MQTT device ID** and a name. The ID is the one learned during Bluetooth setup and is also visible in broker connection or topic logs. The QR serial identifies the physical unit. Home Assistant checks for a live power and relay-state reply before adding the plug.

## Entities

- Power in watts and cumulative energy in watt-hours.
- Relay state, power limit, child lock, indicator light, and power-on behavior.
- Configuration controls for the indicator light, child lock, power-on behavior, power limit, delayed shutoff and duration, and charging protection with its power threshold and duration.
- An **Outlet** switch for explicit on/off commands. It is enabled by default. The integration reads back the relay after a command before updating its state.
- An **Identify** button under **Diagnostic** that pulses the indicator twice, then restores its prior setting. The outlet relay keeps its current state.

Home Assistant polls each plug in small batches every 30 seconds by default. To change the interval, go to **Settings → Devices & services → Zendure Smart Plug Local**, open the plug's options, and choose a polling interval from 10 to 300 seconds. Saving reloads that plug's integration entry. If a measurement request times out, Home Assistant retries it once before marking the plug unavailable.

Open the plug's device page to find the controls under **Configuration**. Home Assistant reads each setting back from the plug before showing the change. The existing diagnostic sensors remain available for dashboards and automations.

## MQTT protocol

The tested plug probes the `1dmCR8` topic family. Request named properties using `iot/1dmCR8/<deviceId>/properties/read` and receive answers from `/1dmCR8/<deviceId>/properties/read/reply`.

```json
{"properties":["power","isSwitch","energyTotal"]}
```

The reply carries the available values under `properties`. The plug reports `power` in tenths of a watt and `energyTotal` in watt-hours. For example, a `power` value of `1370` is 137 W. Power settings such as `outputLimit` and `protectPower` use whole watts. The plug generates its own reply message ID, so the integration serializes requests per device. A reply can omit some fields. The `getAll` request returned an acknowledgment without measurement values.
