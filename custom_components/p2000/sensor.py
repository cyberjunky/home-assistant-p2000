"""The P2000 sensor: the newest emergency service message that passes the filters."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from homeassistant.components.sensor import (
    PLATFORM_SCHEMA as SENSOR_PLATFORM_SCHEMA,
)
from homeassistant.components.sensor import (
    RestoreSensor,
)
from homeassistant.config_entries import SOURCE_IMPORT
from homeassistant.const import (
    ATTR_LATITUDE,
    ATTR_LONGITUDE,
    CONF_ICON,
    CONF_LATITUDE,
    CONF_LONGITUDE,
    CONF_NAME,
    CONF_RADIUS,
    CONF_SCAN_INTERVAL,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import (
    AddConfigEntryEntitiesCallback,
    AddEntitiesCallback,
)
from homeassistant.helpers.typing import ConfigType, DiscoveryInfoType
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import slugify

from .const import (
    ATTRIBUTION,
    CONF_CAPCODES,
    CONF_CONTAINS,
    CONF_DISCIPLINES,
    CONF_NOLOCATION,
    CONF_REGIOS,
    DEFAULT_ICON,
    DEFAULT_NAME,
    DISCIPLINE_ICONS,
    DOMAIN,
    FEED_SITE,
)
from .coordinator import P2000ConfigEntry, P2000Coordinator, P2000Message

_LOGGER = logging.getLogger(__name__)

# The state of a sensor is limited to 255 characters
MAX_STATE_LENGTH = 255

# The old YAML platform, still accepted so it can be imported
PLATFORM_SCHEMA = SENSOR_PLATFORM_SCHEMA.extend(
    {
        vol.Optional(CONF_REGIOS): cv.string,
        vol.Optional(CONF_NAME, default=DEFAULT_NAME): cv.string,
        vol.Optional(CONF_DISCIPLINES): cv.string,
        vol.Optional(CONF_SCAN_INTERVAL): cv.time_period,
        vol.Optional(CONF_RADIUS): vol.Coerce(float),
        vol.Optional(CONF_CAPCODES): cv.string,
        vol.Optional(CONF_LATITUDE): cv.latitude,
        vol.Optional(CONF_LONGITUDE): cv.longitude,
        vol.Optional(CONF_NOLOCATION, default=True): cv.boolean,
        vol.Optional(CONF_CONTAINS): cv.string,
        vol.Optional(CONF_ICON): cv.icon,
    }
)

IMPORTED_KEYS = (
    CONF_NAME,
    CONF_REGIOS,
    CONF_DISCIPLINES,
    CONF_RADIUS,
    CONF_CAPCODES,
    CONF_LATITUDE,
    CONF_LONGITUDE,
    CONF_NOLOCATION,
    CONF_CONTAINS,
)


async def async_setup_platform(
    hass: HomeAssistant,
    config: ConfigType,
    async_add_entities: AddEntitiesCallback,
    discovery_info: DiscoveryInfoType | None = None,
) -> None:
    """Import a P2000 sensor from the YAML configuration into a config entry."""
    import_data = {key: config[key] for key in IMPORTED_KEYS if key in config}
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_IMPORT}, data=import_data
    )
    if result["type"] is FlowResultType.CREATE_ENTRY:
        _LOGGER.warning(
            "The P2000 sensor '%s' was imported from configuration.yaml; "
            "remove it from configuration.yaml and manage it in the UI",
            import_data[CONF_NAME],
        )
    ir.async_create_issue(
        hass,
        DOMAIN,
        f"deprecated_yaml_{slugify(import_data[CONF_NAME])}",
        is_fixable=False,
        is_persistent=False,
        breaks_in_ha_version=None,
        severity=ir.IssueSeverity.WARNING,
        translation_key="deprecated_yaml",
        translation_placeholders={"name": import_data[CONF_NAME]},
    )


async def async_setup_entry(
    hass: HomeAssistant,
    entry: P2000ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the P2000 sensor of a config entry."""
    async_add_entities([P2000Sensor(entry.runtime_data, entry)])


class P2000Sensor(CoordinatorEntity[P2000Coordinator], RestoreSensor):
    """The newest P2000 message that passes the filters."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_translation_key = "message"
    _attr_attribution = ATTRIBUTION

    def __init__(self, coordinator: P2000Coordinator, entry: P2000ConfigEntry) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._attr_unique_id = entry.entry_id
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            entry_type=DeviceEntryType.SERVICE,
            manufacturer="Brandweer Berkel-Enschot",
            model="P2000 livemonitor",
            configuration_url=FEED_SITE,
        )
        self._attributes: dict[str, Any] = {"distance": None}
        self._discipline: str | None = None

    async def async_added_to_hass(self) -> None:
        """Restore the last message, as the feed only reports new ones."""
        await super().async_added_to_hass()
        if self.coordinator.data is not None:
            self._show(self.coordinator.data)
            return
        if (state := await self.async_get_last_state()) is None:
            return
        if (sensor_data := await self.async_get_last_sensor_data()) is not None:
            self._attr_native_value = sensor_data.native_value
        self._attributes = {
            key: value
            for key, value in state.attributes.items()
            if key
            in (
                ATTR_LATITUDE,
                ATTR_LONGITUDE,
                "distance",
                "capcode",
                "regio",
                "regio name",
                "discipline",
                "time",
            )
        }
        self._attributes.setdefault("distance", None)
        self._discipline = self._attributes.get("discipline")

    @callback
    def _handle_coordinator_update(self) -> None:
        """Show a new message."""
        if self.coordinator.data is not None:
            self._show(self.coordinator.data)
        super()._handle_coordinator_update()

    def _show(self, message: P2000Message) -> None:
        self._attr_native_value = message.message[:MAX_STATE_LENGTH]
        self._discipline = message.discipline
        attributes: dict[str, Any] = {}
        # Only messages with a location get coordinates, so they show on the map card
        if message.latitude is not None and message.longitude is not None:
            attributes[ATTR_LATITUDE] = message.latitude
            attributes[ATTR_LONGITUDE] = message.longitude
        # Always present, so templates and automations can rely on it
        attributes["distance"] = message.distance
        attributes["capcode"] = message.capcode
        attributes["regio"] = message.regio
        attributes["regio name"] = message.regio_name
        attributes["discipline"] = message.discipline
        attributes["time"] = message.time
        self._attributes = attributes

    @property
    def icon(self) -> str:
        """Return an icon for the discipline of the message."""
        return DISCIPLINE_ICONS.get(self._discipline or "", DEFAULT_ICON)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the details of the message."""
        return self._attributes
