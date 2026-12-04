"""Adding a P2000 sensor, changing its filters, and importing it from YAML."""

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.p2000.const import DOMAIN

from .conftest import HOME

LOCATION = {"latitude": HOME[0], "longitude": HOME[1]}
DEFAULTS = {
    "regios": [],
    "disciplines": [],
    "capcodes": [],
    "contains": "",
    "nolocation": True,
    "latitude": HOME[0],
    "longitude": HOME[1],
    "radius": 0.0,
}


async def test_add(hass: HomeAssistant, feed) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            "regios": ["20", "21"],
            "disciplines": ["Brandweerdiensten"],
            "capcodes": ["1520001", " 1520002 "],
            "contains": " GRIP ",
            "nolocation": False,
            "location": LOCATION,
            "radius": 10000,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "P2000"
    assert result["data"] == {}
    assert result["options"] == {
        **DEFAULTS,
        "regios": ["20", "21"],
        "disciplines": ["Brandweerdiensten"],
        "capcodes": ["1520001", "1520002"],
        "contains": "GRIP",
        "nolocation": False,
        "radius": 10000.0,
    }


async def test_no_filters_and_feed_down(hass: HomeAssistant, feed) -> None:
    feed.fail(status=503)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"location": LOCATION}
    )
    assert result["errors"] == {"base": "cannot_connect"}
    feed.serve_raw("<html>maintenance</html>")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"location": LOCATION}
    )
    assert result["errors"] == {"base": "cannot_connect"}
    feed.serve([])
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"location": LOCATION}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"] == DEFAULTS


async def test_same_filters_twice(hass: HomeAssistant, feed) -> None:
    MockConfigEntry(domain=DOMAIN, title="P2000", options=DEFAULTS).add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"location": LOCATION}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    # Other filters make another sensor
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"location": LOCATION, "regios": ["13"]}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_change_filters(hass: HomeAssistant, feed) -> None:
    entry = MockConfigEntry(domain=DOMAIN, title="P2000", options=DEFAULTS)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "regios": ["15"],
            "nolocation": True,
            "location": {"latitude": 52.08, "longitude": 4.31},
            "radius": 5000,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert dict(entry.options) == {
        **DEFAULTS,
        "regios": ["15"],
        "latitude": 52.08,
        "longitude": 4.31,
        "radius": 5000.0,
    }
    assert entry.state is config_entries.ConfigEntryState.LOADED


async def test_import(hass: HomeAssistant, feed) -> None:
    yaml = {
        "name": "Amsterdam",
        "regios": "13, 013",
        "disciplines": "Politiediensten,Brandweerdiensten",
        "capcodes": "1301001,1301002",
        "radius": 10000.0,
        "latitude": 52.368,
        "longitude": 4.9036,
        "nolocation": True,
    }
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_IMPORT}, data=yaml
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Amsterdam"
    assert result["data"] == {"legacy_unique_id": "Amsterdam"}
    assert result["options"] == {
        **DEFAULTS,
        "regios": ["13"],
        "disciplines": ["Politiediensten", "Brandweerdiensten"],
        "capcodes": ["1301001", "1301002"],
        "latitude": 52.368,
        "longitude": 4.9036,
        "radius": 10000.0,
    }
    # Every restart imports again, which finds the sensor already there
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_IMPORT}, data=yaml
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_import_defaults_to_home(hass: HomeAssistant, feed) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_IMPORT},
        data={"name": "P2000", "nolocation": True},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"] == DEFAULTS
