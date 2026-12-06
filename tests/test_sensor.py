"""What the P2000 sensor shows as messages come in."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
    mock_restore_cache_with_extra_data,
)

from custom_components.p2000.const import DOMAIN, FEED_URL

from .conftest import AMBU_ARNHEM, AMBU_LATER, FIRE_TILBURG, HOME, POLICE_HAGUE, STARTUP, Item, rss

ENTITY_ID = "sensor.p2000"
OPTIONS = {
    "regios": [],
    "disciplines": [],
    "capcodes": [],
    "contains": "",
    "nolocation": True,
    "latitude": HOME[0],
    "longitude": HOME[1],
    "radius": 0.0,
}


async def setup(hass: HomeAssistant, **options: Any) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, title="P2000", options={**OPTIONS, **options})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def poll(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    freezer.tick(timedelta(seconds=30))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


async def test_new_messages(hass: HomeAssistant, feed, freezer) -> None:
    entry = await setup(hass)
    # What was already in the feed at startup is not news
    state = hass.states.get(ENTITY_ID)
    assert state.state == STATE_UNKNOWN
    assert state.attributes["distance"] is None

    feed.add(AMBU_ARNHEM)
    await poll(hass, freezer)
    state = hass.states.get(ENTITY_ID)
    assert state.state == "A2 Ambu 07126 VWS Arnhem Rit 373413"
    assert state.attributes["icon"] == "mdi:ambulance"
    assert state.attributes["capcode"] == "0920126"
    assert state.attributes["regio"] == "7"
    assert state.attributes["regio name"] == "Gelderland Midden"
    assert state.attributes["discipline"] == "Ambulancediensten"
    assert state.attributes["time"].isoformat() == "2026-12-04T11:32:20+01:00"
    assert state.attributes["attribution"] == "P2000 Livemonitor 2021 HomeAssistant"
    # No coordinates in the message, so nothing to put on the map
    assert "latitude" not in state.attributes
    # The distance stays, so templates do not have to guard for it
    assert state.attributes["distance"] is None

    # Two at the same second: the sensor ends on the last one in time order
    feed.add(FIRE_TILBURG, POLICE_HAGUE)
    await poll(hass, freezer)
    state = hass.states.get(ENTITY_ID)
    assert state.state in (FIRE_TILBURG.message, POLICE_HAGUE.message)

    # Nothing new: the state stays
    last = state.state
    await poll(hass, freezer)
    assert hass.states.get(ENTITY_ID).state == last

    [device] = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert device.identifiers == {(DOMAIN, entry.entry_id)}
    assert device.name == "P2000"
    assert device.entry_type is dr.DeviceEntryType.SERVICE
    entity = er.async_get(hass).async_get(ENTITY_ID)
    assert entity.unique_id == entry.entry_id
    assert entity.translation_key == "message"


async def test_location(hass: HomeAssistant, feed, freezer) -> None:
    await setup(hass, regios=["20"])
    feed.add(FIRE_TILBURG)
    await poll(hass, freezer)
    state = hass.states.get(ENTITY_ID)
    assert state.state == FIRE_TILBURG.message
    assert state.attributes["icon"] == "mdi:fire-truck"
    assert state.attributes["latitude"] == 51.56
    assert state.attributes["longitude"] == 5.07
    # Ringbaan-West is about 1.5 km from home
    assert 1400 < state.attributes["distance"] < 1600


async def filtered(hass, feed, freezer, items: list[Item], **options: Any) -> str:
    await setup(hass, **options)
    for item in items:
        feed.add(item)
        await poll(hass, freezer)
    return hass.states.get(ENTITY_ID).state


async def test_filter_regio(hass: HomeAssistant, feed, freezer) -> None:
    items = [FIRE_TILBURG, AMBU_LATER]
    assert await filtered(hass, feed, freezer, items, regios=["20", "13"]) == FIRE_TILBURG.message


async def test_filter_discipline(hass: HomeAssistant, feed, freezer) -> None:
    items = [AMBU_ARNHEM, POLICE_HAGUE]
    assert (
        await filtered(hass, feed, freezer, items, disciplines=["Ambulancediensten"])
        == AMBU_ARNHEM.message
    )


async def test_filter_radius(hass: HomeAssistant, feed, freezer) -> None:
    # The fire is 1.5 km from home and The Hague is far; a message without a location passes
    items = [AMBU_ARNHEM, FIRE_TILBURG, POLICE_HAGUE]
    assert await filtered(hass, feed, freezer, items, radius=1000) == AMBU_ARNHEM.message


async def test_filter_radius_passes(hass: HomeAssistant, feed, freezer) -> None:
    items = [AMBU_ARNHEM, FIRE_TILBURG]
    assert await filtered(hass, feed, freezer, items, radius=5000) == FIRE_TILBURG.message


async def test_filter_without_location(hass: HomeAssistant, feed, freezer) -> None:
    items = [FIRE_TILBURG, AMBU_LATER]
    assert await filtered(hass, feed, freezer, items, nolocation=False) == FIRE_TILBURG.message


async def test_filter_capcode(hass: HomeAssistant, feed, freezer) -> None:
    items = [AMBU_ARNHEM, POLICE_HAGUE]
    assert await filtered(hass, feed, freezer, items, capcodes=["0920126"]) == AMBU_ARNHEM.message


async def test_filter_contains(hass: HomeAssistant, feed, freezer) -> None:
    items = [POLICE_HAGUE, AMBU_LATER]
    assert await filtered(hass, feed, freezer, items, contains="GRIP") == POLICE_HAGUE.message


async def test_older_message_coming_in_late_is_skipped(hass: HomeAssistant, feed, freezer) -> None:
    items = [AMBU_LATER, AMBU_ARNHEM]
    assert await filtered(hass, feed, freezer, items) == AMBU_LATER.message


async def test_feed_down(hass: HomeAssistant, feed, freezer) -> None:
    entry = await setup(hass)
    feed.fail(status=500)
    await poll(hass, freezer)
    assert hass.states.get(ENTITY_ID).state == STATE_UNAVAILABLE
    # Messages from while the feed was down still count as new
    feed.serve([*STARTUP, AMBU_ARNHEM])
    await poll(hass, freezer)
    assert hass.states.get(ENTITY_ID).state == AMBU_ARNHEM.message

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED


async def test_feed_down_at_startup(hass: HomeAssistant, feed) -> None:
    feed.fail(exc=TimeoutError)
    entry = MockConfigEntry(domain=DOMAIN, title="P2000", options=OPTIONS)
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_restores_last_message(hass: HomeAssistant, feed, freezer) -> None:
    mock_restore_cache_with_extra_data(
        hass,
        [
            (
                State(
                    ENTITY_ID,
                    "Old message",
                    {"capcode": "0920126", "discipline": "Brandweerdiensten", "regio": "7"},
                ),
                {"native_value": "Old message", "native_unit_of_measurement": None},
            )
        ],
    )
    entry = MockConfigEntry(domain=DOMAIN, title="P2000", options=OPTIONS)
    entry.add_to_hass(hass)
    er.async_get(hass).async_get_or_create(
        "sensor", DOMAIN, entry.entry_id, config_entry=entry, suggested_object_id="p2000"
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    state = hass.states.get(ENTITY_ID)
    assert state.state == "Old message"
    assert state.attributes["capcode"] == "0920126"
    # A state saved without a distance, as 2.0.0 did, gets one
    assert state.attributes["distance"] is None
    assert state.attributes["icon"] == "mdi:fire-truck"


async def test_yaml_is_imported(hass: HomeAssistant, feed, freezer) -> None:
    # The entity the YAML sensor made, with its name as unique_id
    registry = er.async_get(hass)
    registry.async_get_or_create("sensor", DOMAIN, "Amsterdam", suggested_object_id="amsterdam")

    assert await async_setup_component(
        hass,
        "sensor",
        {
            "sensor": {
                "platform": DOMAIN,
                "name": "Amsterdam",
                "regios": "13,15",
                "scan_interval": 10,
                "icon": "mdi:fire-truck",
            }
        },
    )
    await hass.async_block_till_done()

    entries = hass.config_entries.async_entries(DOMAIN)
    assert len(entries) == 1
    entry = entries[0]
    assert entry.title == "Amsterdam"
    assert entry.options["regios"] == ["13", "15"]
    assert entry.state is ConfigEntryState.LOADED
    # The entity keeps its entity_id, now owned by the config entry
    entity = registry.async_get("sensor.amsterdam")
    assert entity.unique_id == entry.entry_id
    assert entity.config_entry_id == entry.entry_id
    assert registry.async_get_entity_id("sensor", DOMAIN, "Amsterdam") is None
    assert ir.async_get(hass).async_get_issue(DOMAIN, "deprecated_yaml_amsterdam")

    feed.add(POLICE_HAGUE)
    await poll(hass, freezer)
    assert hass.states.get("sensor.amsterdam").state == POLICE_HAGUE.message


async def test_empty_feed_at_startup(hass: HomeAssistant, feed, freezer) -> None:
    feed.serve([])
    await setup(hass)
    assert hass.states.get(ENTITY_ID).state == STATE_UNKNOWN
    feed.add(AMBU_ARNHEM)
    await poll(hass, freezer)
    assert hass.states.get(ENTITY_ID).state == AMBU_ARNHEM.message


async def test_windows_1252_and_odd_items(
    hass: HomeAssistant, feed, freezer, aioclient_mock
) -> None:
    await setup(hass)
    odd = [
        Item("1234567", "Brand in café", "11:35:00", lat="not a number", lon="5.1"),
        Item("1234568", "No date", "99:99:99"),
    ]
    aioclient_mock.clear_requests()
    aioclient_mock.get(FEED_URL, content=rss([*STARTUP, *odd]).encode("cp1252"))
    await poll(hass, freezer)
    state = hass.states.get(ENTITY_ID)
    assert state.state == "Brand in café"
    assert "latitude" not in state.attributes
