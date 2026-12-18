#!/usr/bin/env bash
set -euo pipefail
umask 077

runtime=/run/zendure-mosquitto
install -d -o mosquitto -g mosquitto -m 700 "$runtime"
install -o mosquitto -g mosquitto -m 600 /data/tls.crt /data/tls.key /data/ca.pem /data/mosquitto.conf /data/mosquitto-passwords "$runtime/"
printf 'remote_password %s\n' "$(cat /data/ha-password)" >> "$runtime/mosquitto.conf"

amqtt -c /data/broker.yml &
plug_broker=$!
mosquitto -c "$runtime/mosquitto.conf" &
ha_broker=$!
trap 'kill "$plug_broker" "$ha_broker" 2>/dev/null || true' EXIT
trap 'exit 143' TERM
trap 'exit 130' INT
wait -n "$plug_broker" "$ha_broker"
