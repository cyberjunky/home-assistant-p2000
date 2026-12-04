"""Constants for the P2000 integration."""

from datetime import timedelta
from typing import Final

from homeassistant.const import Platform

DOMAIN: Final = "p2000"

PLATFORMS: Final[list[Platform]] = [Platform.SENSOR]

# The feed holds the last few minutes of messages (about 40), so this is
# frequent enough to see every message without hammering the volunteer-run server.
UPDATE_INTERVAL: Final = timedelta(seconds=30)

FEED_URL: Final = "http://p2000.brandweer-berkel-enschot.nl/homeassistant/rss.asp"
FEED_SITE: Final = "http://p2000.brandweer-berkel-enschot.nl"
ATTRIBUTION: Final = "P2000 Livemonitor 2021 HomeAssistant"

DEFAULT_NAME: Final = "P2000"

# Options, named after the old YAML keys
CONF_REGIOS: Final = "regios"
CONF_DISCIPLINES: Final = "disciplines"
CONF_CAPCODES: Final = "capcodes"
CONF_CONTAINS: Final = "contains"
CONF_NOLOCATION: Final = "nolocation"
CONF_LOCATION: Final = "location"

# Kept in the entry data of an imported YAML sensor, to take over its entity
CONF_LEGACY_UNIQUE_ID: Final = "legacy_unique_id"

# The Dutch safety regions (veiligheidsregio's) as the feed numbers them
REGIOS: Final = [str(number) for number in range(1, 26)]

DISCIPLINES: Final = [
    "Ambulancediensten",
    "Brandweerdiensten",
    "Politiediensten",
    "Gereserveerd",
    "Lifeliner",
]

DISCIPLINE_ICONS: Final = {
    "Ambulancediensten": "mdi:ambulance",
    "Brandweerdiensten": "mdi:fire-truck",
    "Politiediensten": "mdi:car-emergency",
    "Gereserveerd": "mdi:car-emergency",
    "Lifeliner": "mdi:helicopter",
}
DEFAULT_ICON: Final = "mdi:ambulance"
