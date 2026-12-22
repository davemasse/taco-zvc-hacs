"""Constants for the Taco ZVC Monitor integration."""

DOMAIN = "taco_zvc_monitor"

MANUFACTURER = "Taco Comfort Solutions"
# Model number's trailing digit is the zone count (ZVC403/404/405/406),
# so the model string is built as f"{MODEL_PREFIX}{zone_count}" at runtime.
MODEL_PREFIX = "ZVC40"

# Service 1 — Device Info
SERVICE_DEVICE_INFO = "38f63141-02b6-403c-810c-7e1253f474eb"
CHAR_SERIAL_NUMBER = "38f63143-02b6-403c-810c-7e1253f474eb"
CHAR_SYSTEM_NAME = "38f63146-02b6-403c-810c-7e1253f474eb"
CHAR_FIRMWARE_VERSION = "38f63142-02b6-403c-810c-7e1253f474eb"

# Service 2 — Zone Data
SERVICE_ZONE_DATA = "1b423141-e0eb-4d9e-a86b-dcabcc3565b9"
CHAR_ZONE_COUNT = "1b42314a-e0eb-4d9e-a86b-dcabcc3565b9"
CHAR_ZONE_NAMES = "1b423149-e0eb-4d9e-a86b-dcabcc3565b9"
# networkThermostatInputStatus: 20-byte array, one zone bitmask per network
# device; byte[19] (the last byte) is the primary ZVC. Only trusted as "any
# thermostat calling": while Zone 1 priority holds other zones off, the
# firmware sets every zone's bit regardless of which zone is calling.
CHAR_THERMOSTAT_STATUS = "1b423151-e0eb-4d9e-a86b-dcabcc3565b9"
# networkZoneStatus: same layout; which zone valves are open.
CHAR_ZONE_STATUS = "1b423152-e0eb-4d9e-a86b-dcabcc3565b9"
# networkDIPInputStatus: 1 byte, DIP1..DIP6 = bits 0..5.
CHAR_DIP_STATUS = "1b423144-e0eb-4d9e-a86b-dcabcc3565b9"

# (bit mask, translation key) for each DIP switch.
DIP_SWITCHES: tuple[tuple[int, str], ...] = (
    (0x01, "dip_expansion"),
    (0x02, "dip_zone_1_priority"),
    (0x04, "dip_primary_pump_aux2"),
    (0x08, "dip_post_purge"),
    (0x10, "dip_pump_exercise"),
    (0x20, "dip_time_delay_2w"),
)

MIN_ZONES = 3
MAX_ZONES = 6
ZONE_NAME_FIELD_LEN = 20  # bytes, fixed-width null-terminated ASCII

RECONNECT_INTERVAL = 10  # seconds, matches the confirmed-working watch.py behavior
CONNECT_TIMEOUT = 20  # seconds

# Config entry data / options keys
CONF_ADDRESS = "address"
CONF_SERIAL_NUMBER = "serial_number"
CONF_FIRMWARE = "firmware"
CONF_SYSTEM_NAME = "system_name"
CONF_ZONE_COUNT = "zone_count"
CONF_DEVICE_ZONE_NAMES = "device_zone_names"
CONF_USER_ZONE_NAMES = "user_zone_names"

# Discovery confidence levels, used in the config flow device picker
CONFIDENCE_HIGH = "high"
CONFIDENCE_MEDIUM = "medium"
CONFIDENCE_LOW = "low"

APPLE_MANUFACTURER_ID = 76
NAME_HINTS = ("taco", "zvc", "b1")
