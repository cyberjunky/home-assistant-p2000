"""Config flow for the P2000 integration."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE, CONF_NAME, CONF_RADIUS
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.selector import (
    BooleanSelector,
    LocationSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
)

from .const import (
    CONF_CAPCODES,
    CONF_CONTAINS,
    CONF_DISCIPLINES,
    CONF_LEGACY_UNIQUE_ID,
    CONF_LOCATION,
    CONF_NOLOCATION,
    CONF_REGIOS,
    DEFAULT_NAME,
    DISCIPLINES,
    DOMAIN,
    REGIOS,
)
from .coordinator import FeedError, P2000ConfigEntry, async_fetch_feed

_LOGGER = logging.getLogger(__name__)

FILTER_SCHEMA = vol.Schema(
    {
        vol.Optional(CONF_REGIOS): SelectSelector(
            SelectSelectorConfig(
                options=REGIOS,
                multiple=True,
                sort=False,
                mode=SelectSelectorMode.DROPDOWN,
                translation_key=CONF_REGIOS,
            )
        ),
        vol.Optional(CONF_DISCIPLINES): SelectSelector(
            SelectSelectorConfig(
                options=DISCIPLINES,
                multiple=True,
                custom_value=True,
                mode=SelectSelectorMode.DROPDOWN,
            )
        ),
        vol.Optional(CONF_CAPCODES): SelectSelector(
            SelectSelectorConfig(options=[], multiple=True, custom_value=True)
        ),
        vol.Optional(CONF_CONTAINS): TextSelector(),
        vol.Required(CONF_NOLOCATION, default=True): BooleanSelector(),
        vol.Required(CONF_LOCATION): LocationSelector(),
        vol.Required(CONF_RADIUS, default=0): NumberSelector(
            NumberSelectorConfig(
                min=0,
                max=500_000,
                step=100,
                unit_of_measurement="m",
                mode=NumberSelectorMode.BOX,
            )
        ),
    }
)


def _split(value: str | list[str] | None, strip: str | None = None) -> list[str]:
    """Return a YAML comma separated value, or the values of a selector, as a list."""
    if not value:
        return []
    items = value.split(",") if isinstance(value, str) else value
    stripped = (item.strip().lstrip(strip) if strip else item.strip() for item in items)
    return list(dict.fromkeys(item for item in stripped if item))


def options_from_input(user_input: dict[str, Any]) -> dict[str, Any]:
    """Return the entry options for what was entered in the form."""
    location = user_input[CONF_LOCATION]
    options: dict[str, Any] = {
        # The feed numbers regions without leading zeros
        CONF_REGIOS: _split(user_input.get(CONF_REGIOS), strip="0"),
        CONF_DISCIPLINES: _split(user_input.get(CONF_DISCIPLINES)),
        CONF_CAPCODES: _split(user_input.get(CONF_CAPCODES)),
        CONF_CONTAINS: (user_input.get(CONF_CONTAINS) or "").strip(),
        CONF_NOLOCATION: user_input.get(CONF_NOLOCATION, True),
        CONF_LATITUDE: float(location[CONF_LATITUDE]),
        CONF_LONGITUDE: float(location[CONF_LONGITUDE]),
        CONF_RADIUS: float(user_input.get(CONF_RADIUS) or 0),
    }
    return options


def suggested_values(hass: HomeAssistant, options: dict[str, Any]) -> dict[str, Any]:
    """Return the form values for the entry options; a new entry centres on home."""
    values = {
        key: options[key]
        for key in (CONF_REGIOS, CONF_DISCIPLINES, CONF_CAPCODES, CONF_CONTAINS, CONF_NOLOCATION)
        if options.get(key) not in (None, "", [])
    }
    values[CONF_LOCATION] = {
        CONF_LATITUDE: options.get(CONF_LATITUDE, hass.config.latitude),
        CONF_LONGITUDE: options.get(CONF_LONGITUDE, hass.config.longitude),
    }
    values[CONF_RADIUS] = options.get(CONF_RADIUS, 0)
    return values


class P2000ConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for P2000."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Set up a sensor with its filters."""
        errors: dict[str, str] = {}

        if user_input is not None:
            options = options_from_input(user_input)
            self._async_abort_entries_match(options)
            try:
                await async_fetch_feed(self.hass)
            except FeedError as err:
                _LOGGER.debug("Cannot read the P2000 feed: %s", err)
                errors["base"] = "cannot_connect"
            except Exception:
                _LOGGER.exception("Unexpected exception")
                errors["base"] = "unknown"
            else:
                return self.async_create_entry(title=DEFAULT_NAME, data={}, options=options)

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                FILTER_SCHEMA, user_input or suggested_values(self.hass, {})
            ),
            errors=errors,
        )

    async def async_step_import(self, import_data: dict[str, Any]) -> ConfigFlowResult:
        """Import a sensor from the YAML configuration."""
        name = import_data.get(CONF_NAME) or DEFAULT_NAME
        self._async_abort_entries_match({CONF_LEGACY_UNIQUE_ID: name})

        options = options_from_input(
            {
                **import_data,
                CONF_LOCATION: {
                    CONF_LATITUDE: import_data.get(CONF_LATITUDE, self.hass.config.latitude),
                    CONF_LONGITUDE: import_data.get(CONF_LONGITUDE, self.hass.config.longitude),
                },
            }
        )
        _LOGGER.info("Importing the P2000 sensor %s from YAML", name)
        return self.async_create_entry(
            title=name, data={CONF_LEGACY_UNIQUE_ID: name}, options=options
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: P2000ConfigEntry) -> P2000OptionsFlow:
        """Get the options flow for this handler."""
        return P2000OptionsFlow()


class P2000OptionsFlow(OptionsFlowWithReload):
    """Change the filters of a P2000 sensor."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Manage the filters."""
        if user_input is not None:
            return self.async_create_entry(data=options_from_input(user_input))

        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                FILTER_SCHEMA, suggested_values(self.hass, dict(self.config_entry.options))
            ),
        )
