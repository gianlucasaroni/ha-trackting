"""Constants for the Trackting GPS integration."""
from typing import Final
from homeassistant.const import Platform

DOMAIN: Final = "trackting"
MANUFACTURER: Final = "Trackting s.r.l."

# Configuration keys
CONF_USERNAME: Final = "username"
CONF_PASSWORD: Final = "password"
CONF_BASE_URL: Final = "base_url"
CONF_SCAN_INTERVAL: Final = "scan_interval"

# Defaults
DEFAULT_BASE_URL: Final = "https://saapp.azurewebsites.net"
DEFAULT_SCAN_INTERVAL: Final = 300  # 5 minutes
MIN_SCAN_INTERVAL: Final = 60       # 1 minute

# Supported platforms
PLATFORMS: Final = [
    Platform.DEVICE_TRACKER,
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
]

# Attributes
ATTR_DEVICE_ID: Final = "device_id"
ATTR_IMEI: Final = "imei"
ATTR_SERIAL: Final = "serial"
ATTR_MODEL: Final = "model"
ATTR_LAST_SEEN: Final = "last_seen"
ATTR_IS_ALARM: Final = "is_alarm"
ATTR_IS_MOVING: Final = "is_moving"
ATTR_SPEED: Final = "speed"
ATTR_HEADING: Final = "heading"
ATTR_ADDRESS: Final = "address"
ATTR_LAST_TELEMETRY_AT: Final = "last_telemetry_at"
ATTR_LAST_EVENT_TYPE: Final = "last_event_type"
