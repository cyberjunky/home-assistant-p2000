"""Data coordinator for the P2000 integration."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, replace
from datetime import datetime
from email.utils import parsedate_to_datetime
from typing import Any
from xml.etree import ElementTree as ET

import aiohttp
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE, CONF_RADIUS
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util.location import distance

from .const import (
    CONF_CAPCODES,
    CONF_CONTAINS,
    CONF_DISCIPLINES,
    CONF_NOLOCATION,
    CONF_REGIOS,
    DOMAIN,
    FEED_URL,
    UPDATE_INTERVAL,
)

type P2000ConfigEntry = ConfigEntry[P2000Coordinator]

_LOGGER = logging.getLogger(__name__)


class FeedError(Exception):
    """The feed could not be read."""


@dataclass(frozen=True, slots=True)
class P2000Message:
    """A message from the feed."""

    message: str
    capcode: str
    regio: str
    regio_name: str
    discipline: str
    time: datetime
    latitude: float | None
    longitude: float | None
    distance: int | None = None


def _text(item: ET.Element, tag: str) -> str:
    """Return the stripped text of a child element, or an empty string."""
    return (item.findtext(tag) or "").strip()


def _coordinate(value: str) -> float | None:
    try:
        return float(value) if value else None
    except ValueError:
        return None


def parse_feed(raw: bytes) -> list[P2000Message]:
    """Parse the RSS feed into messages, oldest first."""
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        # The feed has no encoding declaration; older ASP pages send Windows-1252
        text = raw.decode("cp1252", errors="replace")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as err:
        raise FeedError(f"Invalid feed: {err}") from err
    if root.tag != "rss":
        raise FeedError(f"Not an RSS feed, root element is <{root.tag}>")

    messages: list[P2000Message] = []
    for item in root.iter("item"):
        try:
            time = parsedate_to_datetime(_text(item, "pubDate"))
        except TypeError, ValueError:
            _LOGGER.debug("Skipping message without a valid date: %s", _text(item, "title"))
            continue
        latitude = _coordinate(_text(item, "lat"))
        longitude = _coordinate(_text(item, "lon"))
        if latitude is None or longitude is None:
            latitude = longitude = None
        messages.append(
            P2000Message(
                message=_text(item, "message"),
                capcode=_text(item, "code"),
                regio=_text(item, "RegCode").lstrip("0"),
                regio_name=_text(item, "RegName"),
                discipline=_text(item, "Dienst"),
                time=time,
                latitude=latitude,
                longitude=longitude,
            )
        )
    # The feed lists the newest message first
    messages.sort(key=lambda message: message.time)
    return messages


async def async_fetch_feed(hass: HomeAssistant) -> list[P2000Message]:
    """Download and parse the feed."""
    session = async_get_clientsession(hass)
    try:
        async with asyncio.timeout(15):
            response = await session.get(FEED_URL)
            response.raise_for_status()
            raw = await response.read()
    except aiohttp.ClientError as err:
        raise FeedError(f"Error fetching {FEED_URL}: {err}") from err
    except TimeoutError as err:
        raise FeedError(f"Timeout fetching {FEED_URL}") from err
    return parse_feed(raw)


class MessageFilter:
    """The filters of a config entry, as the old YAML sensor applied them."""

    def __init__(self, options: dict[str, Any]) -> None:
        """Initialize from the entry options."""
        self.regios = set(options.get(CONF_REGIOS) or [])
        self.disciplines = set(options.get(CONF_DISCIPLINES) or [])
        self.capcodes = {code.strip() for code in options.get(CONF_CAPCODES) or [] if code.strip()}
        self.contains: str = options.get(CONF_CONTAINS) or ""
        self.nolocation: bool = options.get(CONF_NOLOCATION, True)
        self.radius: float = options.get(CONF_RADIUS) or 0
        self.latitude: float = options[CONF_LATITUDE]
        self.longitude: float = options[CONF_LONGITUDE]

    def apply(self, message: P2000Message) -> P2000Message | None:
        """Return the message with its distance if it passes the filters, else None."""
        if self.regios and message.regio not in self.regios:
            return None
        if self.disciplines and message.discipline not in self.disciplines:
            return None
        event_distance = None
        if message.latitude is not None and message.longitude is not None:
            event_distance = round(
                distance(self.latitude, self.longitude, message.latitude, message.longitude) or 0
            )
            if self.radius and event_distance > self.radius:
                return None
        elif not self.nolocation:
            return None
        if self.capcodes and message.capcode not in self.capcodes:
            return None
        if self.contains and self.contains not in message.message:
            return None
        if not message.message:
            return None
        return replace(message, distance=event_distance)


class P2000Coordinator(DataUpdateCoordinator[P2000Message | None]):
    """Polls the feed and keeps the newest message that passes the filters.

    Like the old YAML sensor, messages that were already in the feed when Home
    Assistant started are skipped, so a restart does not repeat an old message;
    the sensor restores its last state instead.
    """

    config_entry: P2000ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: P2000ConfigEntry) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
        )
        self._filter = MessageFilter(dict(entry.options))
        self._started = False
        self._last_time: datetime | None = None
        # Messages seen with the time of the newest one, as several share a second
        self._seen_at_last_time: set[tuple[str, str]] = set()

    async def _async_update_data(self) -> P2000Message | None:
        """Fetch the feed and return the newest new message that passes the filters."""
        try:
            messages = await async_fetch_feed(self.hass)
        except FeedError as err:
            raise UpdateFailed(str(err)) from err

        latest = self.data
        for message in messages:
            key = (message.capcode, message.message)
            if self._last_time is not None and (
                message.time < self._last_time
                or (message.time == self._last_time and key in self._seen_at_last_time)
            ):
                continue
            if message.time != self._last_time:
                self._last_time = message.time
                self._seen_at_last_time = set()
            self._seen_at_last_time.add(key)
            if not self._started:
                continue
            _LOGGER.debug("New P2000 message at %s: %s", message.time, message.message)
            if matched := self._filter.apply(message):
                _LOGGER.debug("Message passes the filters: %s", matched)
                latest = matched

        self._started = True
        return latest
