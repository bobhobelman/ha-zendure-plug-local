#!/usr/bin/env bash
set -euo pipefail
umask 077

data=$(python3 /app/bootstrap.py)
runtime=/run/zendure-mosquitto
install -d -o mosquitto -g mosquitto -m 700 "$runtime"
install -o mosquitto -g mosquitto -m 600 "$data"/{tls.crt,tls.key,ca.pem,mosquitto-passwords} "$runtime/"
awk '
    function add_registration_routes() {
        if (!register_in) print "topic /1dmCR8/+/register in 0"
        if (!register_out) print "topic iot/1dmCR8/+/register/replay out 0"
    }
    $1 == "connection" {
        if (zendure_bridge) add_registration_routes()
        zendure_bridge = ($2 == "zendure-plugs")
        register_in = register_out = 0
    }
    zendure_bridge && $1 == "topic" && $2 == "/1dmCR8/+/register" &&
        ($3 == "in" || $3 == "both") { register_in = 1 }
    zendure_bridge && $1 == "topic" && $2 == "iot/1dmCR8/+/register/replay" &&
        ($3 == "out" || $3 == "both") { register_out = 1 }
    { print }
    END { if (zendure_bridge) add_registration_routes() }
' "$data/mosquitto.conf" > "$runtime/mosquitto.conf"
printf 'remote_password %s\n' "$(cat "$data/ha-password")" >> "$runtime/mosquitto.conf"
chown mosquitto:mosquitto "$runtime/mosquitto.conf"

amqtt -c "$data/broker.yml" &
plug_broker=$!
ha_broker=
discovery=
cleanup() {
    kill "$plug_broker" ${ha_broker:+"$ha_broker"} ${discovery:+"$discovery"} 2>/dev/null || true
    wait "$plug_broker" ${ha_broker:+"$ha_broker"} ${discovery:+"$discovery"} 2>/dev/null || true
}
trap cleanup EXIT
trap 'exit 143' TERM
trap 'exit 130' INT
if [[ "$data" == /data/managed ]]; then
    python3 /app/bootstrap.py wait "$data"
    kill -0 "$plug_broker"
fi
mosquitto -c "$runtime/mosquitto.conf" &
ha_broker=$!
if [[ "$data" == /data/managed ]]; then
    python3 /app/bootstrap.py announce "$data" &
    discovery=$!
fi
wait -n "$plug_broker" "$ha_broker"
