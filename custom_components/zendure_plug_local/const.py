"""Constants for the Zendure Smart Plug Local integration."""

import re
from typing import Final

DOMAIN: Final = "zendure_plug_local"
CONFIG_ENTRY_MINOR_VERSION: Final = 2
PRODUCT_KEY: Final = "1dmCR8"
DEVICE_ID_PATTERN: Final = re.compile(r"[A-Za-z0-9_-]{1,64}")
CONF_POLL_INTERVAL: Final = "poll_interval"
DEFAULT_POLL_INTERVAL: Final = 30
MIN_POLL_INTERVAL: Final = 10
MAX_POLL_INTERVAL: Final = 300

POWER: Final = "power"
RELAY: Final = "isSwitch"
ENERGY: Final = "energyTotal"
OUTPUT_LIMIT: Final = "outputLimit"
INDICATOR: Final = "lampSwitch"
CHILD_LOCK: Final = "childLock"
POWER_ON_BEHAVIOR: Final = "memoryState"
SHUTOFF_DELAY_ENABLED: Final = "delayedSwitch"
SHUTOFF_DELAY: Final = "delayedDuration"
PROTECTION_ENABLED: Final = "protectSwitch"
PROTECTION_POWER: Final = "protectPower"
PROTECTION_DURATION: Final = "duration"
POWER_ON_STATES: Final = {0: "off", 1: "on", 2: "restore"}
WRITE_TOGETHER: Final = (
    (SHUTOFF_DELAY_ENABLED, SHUTOFF_DELAY),
    (PROTECTION_ENABLED, PROTECTION_POWER, PROTECTION_DURATION),
)

MEASUREMENT_FIELDS: Final = (POWER, RELAY, ENERGY)
SETTING_GROUPS: Final = (
    (OUTPUT_LIMIT, INDICATOR, CHILD_LOCK),
    (POWER_ON_BEHAVIOR, SHUTOFF_DELAY_ENABLED, SHUTOFF_DELAY),
    (PROTECTION_ENABLED, PROTECTION_POWER, PROTECTION_DURATION),
)
