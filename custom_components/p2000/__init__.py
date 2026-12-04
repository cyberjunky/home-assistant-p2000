"""The P2000 integration: emergency service messages in the Netherlands."""

from __future__ import annotations

import logging

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from .const import CONF_LEGACY_UNIQUE_ID, DOMAIN, PLATFORMS
from .coordinator import P2000ConfigEntry, P2000Coordinator

_LOGGER = logging.getLogger(__name__)


def _async_adopt_yaml_entity(hass: HomeAssistant, entry: P2000ConfigEntry) -> None:
    """Hand the entity of an imported YAML sensor to the config entry.

    The YAML sensor used its name as unique_id. Giving its registry entry the
    new unique_id keeps the entity_id, so automations, cards and history stay.
    """
    if not (legacy_unique_id := entry.data.get(CONF_LEGACY_UNIQUE_ID)):
        return
    registry = er.async_get(hass)
    if registry.async_get_entity_id(Platform.SENSOR, DOMAIN, entry.entry_id):
        return
    entity_id = registry.async_get_entity_id(Platform.SENSOR, DOMAIN, legacy_unique_id)
    if not entity_id:
        return
    entity = registry.async_get(entity_id)
    if entity is None or entity.config_entry_id not in (None, entry.entry_id):
        return
    _LOGGER.info("Taking over %s from the YAML configuration", entity_id)
    registry.async_update_entity(
        entity_id, new_unique_id=entry.entry_id, config_entry_id=entry.entry_id
    )


async def async_setup_entry(hass: HomeAssistant, entry: P2000ConfigEntry) -> bool:
    """Set up P2000 from a config entry."""
    _async_adopt_yaml_entity(hass, entry)

    coordinator = P2000Coordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: P2000ConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
