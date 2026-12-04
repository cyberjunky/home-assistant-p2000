"""A fake of the P2000 RSS feed, in the shape the live feed has.

The feed lists the newest message first. Most messages have no coordinates,
and messages from the same incident often share a second.
"""

from __future__ import annotations

from dataclasses import dataclass

import pytest
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.p2000.const import FEED_URL

# The test instance has its home in San Diego;
# The tests move home to Tilburg so distances in the Netherlands make sense.
HOME = (51.5606, 5.0919)


@dataclass
class Item:
    """A message in the feed."""

    code: str
    message: str
    time: str
    regcode: str = "07"
    regname: str = "Gelderland Midden"
    dienst: str = "Ambulancediensten"
    lat: str = ""
    lon: str = ""

    def xml(self) -> str:
        return f"""<item>
<title>{self.code} - {self.message}</title>
<code>{self.code}</code>
<message>{self.message}</message>
<lon>{self.lon}</lon>
<lat>{self.lat}</lat>
<RegCode>{self.regcode}</RegCode>
<RegName>{self.regname}</RegName>
<Dienst>{self.dienst}</Dienst>
<author>P2000 Livemonitor 2021 HomeAssistant</author>
<link>http://p2000.brandweer-berkel-enschot.nl/LiveMonitor.aspx</link>
<category>P2000</category>
<pubDate>Fri, 4 Dec 2026 {self.time} +0100</pubDate>
<guid></guid>
</item>"""


# What was in the feed when Home Assistant started
STARTUP = [
    Item("0920107", "A2 Ambu 07107 - Arnhem Rit 373411", "11:31:55"),
    Item(
        "0736900",
        "Aanrijding letsel A28 Re 8,4 Zeist",
        "11:30:05",
        regcode="09",
        regname="Utrecht",
        dienst="Politiediensten",
        lat="52.0901842",
        lon="5.2333",
    ),
]

# Messages that come in later
AMBU_ARNHEM = Item("0920126", "A2 Ambu 07126 VWS Arnhem Rit 373413", "11:32:20")
FIRE_TILBURG = Item(
    "1520001",
    "P 1 BRT-01 Buitenbrand Ringbaan-West Tilburg",
    "11:33:10",
    regcode="20",
    regname="Midden- en West-Brabant",
    dienst="Brandweerdiensten",
    lat="51.5600",
    lon="5.0700",
)
AMBU_LATER = Item("0920107", "A1 Ambu 07107 Velp Rit 373420", "11:34:00")
POLICE_HAGUE = Item(
    "0315999",
    "Prio 1 GRIP 1 Den Haag Centrum",
    "11:33:10",
    regcode="15",
    regname="Haaglanden",
    dienst="Politiediensten",
    lat="52.0799",
    lon="4.3113",
)


def rss(items: list[Item]) -> str:
    """Return the feed for these messages, newest first as the live feed has them."""
    body = "\n".join(item.xml() for item in sorted(items, key=lambda i: i.time, reverse=True))
    return f"""<rss version="2.0">
<channel>
<language>NL</language>
<ttl>60</ttl>
<title>2021 HomeAssistant live p2000 monitor</title>
<meta http-equiv="Content-Type" content="text/html; charset=utf-8" />
<link>http://p2000.brandweer-berkel-enschot.nl</link>
<description>Brandweer Berkel-Enschot live p2000 monitor</description>
{body}
</channel>
</rss>
"""


class Feed:
    """The feed as the mocked server serves it."""

    def __init__(self, aioclient_mock: AiohttpClientMocker) -> None:
        self._mock = aioclient_mock
        self.items: list[Item] = []
        self.serve(STARTUP)

    def serve(self, items: list[Item]) -> None:
        self.items = list(items)
        self._mock.clear_requests()
        self._mock.get(FEED_URL, text=rss(self.items))

    def add(self, *items: Item) -> None:
        self.serve([*self.items, *items])

    def fail(self, **kwargs) -> None:
        self._mock.clear_requests()
        self._mock.get(FEED_URL, **kwargs)

    def serve_raw(self, text: str) -> None:
        self._mock.clear_requests()
        self._mock.get(FEED_URL, text=text)


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    return


@pytest.fixture
async def home(hass):
    await hass.config.async_update(latitude=HOME[0], longitude=HOME[1])


@pytest.fixture
def feed(aioclient_mock: AiohttpClientMocker, home) -> Feed:
    return Feed(aioclient_mock)
