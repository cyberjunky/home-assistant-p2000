[![GitHub Release][releases-shield]][releases]
[![GitHub Activity][commits-shield]][commits]
[![License][license-shield]](LICENSE)
![Project Maintenance][maintenance-shield]

[![Donate via PayPal](https://img.shields.io/badge/Donate-PayPal-blue.svg?style=for-the-badge&logo=paypal)](https://www.paypal.me/cyberjunkynl/)
[![Sponsor on GitHub](https://img.shields.io/badge/Sponsor-GitHub-red.svg?style=for-the-badge&logo=github)](https://github.com/sponsors/cyberjunky)

# P2000 Sensor Custom Integration

A Home Assistant custom integration that follows P2000, the paging network of the Dutch emergency services. A sensor shows the newest P2000 message that passes your filters (region, discipline, capcode, text, distance), so you can display it, put it on a map and trigger automations on it.

The messages come from the RSS feed of the [P2000 livemonitor](http://p2000.brandweer-berkel-enschot.nl) kindly provided by Erwin of Brandweer Berkel-Enschot.

## Supported Features

- One sensor per set of filters; add the integration again for another sensor (for example one for your town and one for the whole country)
- Filter on safety region (veiligheidsregio), discipline, capcode, message text and distance from a location
- Latitude and longitude attributes when the message has a location, so the sensor shows on the map card
- An icon that follows the discipline: ambulance, fire truck, police car or helicopter
- Filters can be changed at any time, without a restart
- Existing YAML sensors are imported automatically, keeping their entity ID

## Screenshots

![P2000 sensor](screenshots/p2000sensor.png)
![P2000 on the map](screenshots/p2000map.png)
![Several P2000 sensors](screenshots/p2000multi.png)

## Requirements

- Home Assistant 2026.3.0 or newer
- Internet access to `p2000.brandweer-berkel-enschot.nl`

## Installation

### HACS (Recommended)

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=cyberjunky&repository=home-assistant-p2000&category=integration)

Alternatively:

1. Install [HACS](https://hacs.xyz) if not already installed
2. Search for "P2000 Sensor" in HACS
3. Click **Download**
4. Restart Home Assistant
5. Add via Settings → Devices & Services

### Manual Installation

1. Copy the `custom_components/p2000` folder to your `<config>/custom_components/` directory
2. Restart Home Assistant
3. Add via Settings → Devices & Services

## Configuration

### Adding the Integration

[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=p2000)

1. Navigate to **Settings** → **Devices & Services**
2. Click **+ Add Integration**
3. Search for **"P2000 Sensor"**
4. Set the filters; leave a filter empty to not filter on it:
   - **Regions**: Only messages from these safety regions (1 Groningen ... 25 Flevoland)
   - **Disciplines**: Only messages for these services: `Ambulancediensten`, `Brandweerdiensten`, `Politiediensten`, `Gereserveerd`, `Lifeliner`; you can type another value the feed uses
   - **Capcodes**: Only messages for these capcodes, in full 7 digit notation such as `0920126` (see [capcode.nl](http://capcode.nl))
   - **Message contains**: Only messages containing this text, exactly as written (case sensitive), for example `GRIP`
   - **Include messages without a location**: Most messages have no coordinates; turn this off to only get messages that do
   - **Centre**: The centre for the radius and the `distance` attribute, your home by default
   - **Radius**: Only messages with a location within this many meters of the centre; `0` turns the radius filter off

The sensor is named after the entry, `P2000` (`sensor.p2000`). To add another sensor with other filters, add the integration again, and rename the entry or device to tell them apart.

The feed is read every 30 seconds. Messages that were already in the feed when Home Assistant started are skipped, so a restart does not repeat an old message; the sensor keeps its last message instead.

### Changing the Filters

1. Go to **Settings** → **Devices & Services** → **P2000 Sensor**
2. Click **Configure** on the entry
3. Change the filters and click **Submit**

The changes apply immediately.

### Sensor State and Attributes

The state is the text of the message. The attributes are:

| Attribute | Example | Notes |
| --- | --- | --- |
| `latitude`, `longitude` | `51.56`, `5.07` | Only when the message has a location |
| `distance` | `1432` | Meters from the centre, `None` when the message has no location |
| `capcode` | `1520001` | |
| `regio` | `20` | Safety region number |
| `regio name` | `Midden- en West-Brabant` | |
| `discipline` | `Brandweerdiensten` | |
| `time` | `2026-12-04T11:33:10+01:00` | When the message was sent |

### Migrating from YAML

> **Note:** YAML configuration is deprecated as of v2.0.0

If you configured this integration in `configuration.yaml`, every `platform: p2000` sensor is **automatically imported** as an entry on your first restart after updating, with its filters as options. The sensor keeps its entity ID (such as `sensor.p2000` or `sensor.amsterdam`), so your automations and cards keep working.

**Your old YAML config** (will be migrated):

```yaml
sensor:
  - platform: p2000
    name: Amsterdam
    regios: 13
    disciplines: Politiediensten
    radius: 10000
    latitude: 52.3680
    longitude: 4.9036
    scan_interval: 10  # Ignored - the feed is read every 30 seconds
    icon: mdi:fire-truck  # Ignored - set an icon in the entity settings if you like
```

**After migration:**

1. Remove the `platform: p2000` sensors from `configuration.yaml` (a repair issue reminds you)
2. Restart Home Assistant
3. Change the filters via **Settings** → **Devices & Services** → **P2000 Sensor** → **Configure**

## Advanced Usage

### Automation Example

Send a notification for every new message, with a link to the location:

```yaml
automation:
  - alias: "P2000 message"
    triggers:
      - trigger: state
        entity_id: sensor.p2000
    conditions:
      - condition: time
        after: "07:00:00"
        before: "23:00:00"
    actions:
      - action: notify.mobile_app_your_phone
        data:
          title: "P2000 - {{ state_attr('sensor.p2000', 'discipline') }}"
          message: >
            {{ states('sensor.p2000') }} (Capcode: {{ state_attr('sensor.p2000', 'capcode') }})
          data:
            url: "https://www.google.com/maps/search/?api=1&query={{ state_attr('sensor.p2000', 'latitude') }},{{ state_attr('sensor.p2000', 'longitude') }}"
```

### Dashboard Example

```yaml
type: vertical-stack
cards:
  - type: entities
    entities:
      - entity: sensor.p2000
        name: P2000 Netherlands
      - entity: sensor.amsterdam
        name: P2000 Amsterdam
  - type: map
    title: P2000 Netherlands & Amsterdam
    default_zoom: 7
    entities:
      - entity: sensor.p2000
      - entity: zone.home
      - entity: sensor.amsterdam
```

## Troubleshooting

### Enable Debug Logging

Add to `configuration.yaml`:

```yaml
logger:
  default: info
  logs:
    custom_components.p2000: debug
```

Alternatively, enable debug logging via the UI in **Settings** → **Devices & Services** → **P2000 Sensor** → **Enable debug logging**. Then perform any steps to reproduce the issue and disable debug logging again. It will download the relevant log file automatically.

### Common Issues

**The sensor stays unknown:**

- No message has passed your filters since Home Assistant started; try fewer filters
- Most messages have no location: with **Include messages without a location** turned off, or a radius set, many messages are filtered out

**The sensor is unavailable:**

- The feed could not be read; check that `http://p2000.brandweer-berkel-enschot.nl/homeassistant/rss.asp` opens in a browser

## Development

Quick-start (from project root):

```bash
uv venv -p 3.14 .venv
uv pip install -r requirements_test.txt
.venv/bin/pytest -q        # run the tests
uvx ruff check custom_components tests
uvx ruff format --check custom_components tests
```

For the full lint run (pre-commit + vulture): `pip install -r requirements_lint.txt && ./scripts/lint`.

## 💖 Support This Project

If you find this library useful for your projects, please consider supporting its continued development and maintenance:

### 🌟 Ways to Support

- **⭐ Star this repository** - Help others discover the project
- **💰 Financial Support** - Contribute to development and hosting costs
- **🐛 Report Issues** - Help improve stability and compatibility
- **📖 Spread the Word** - Share with other developers

### 💳 Financial Support Options

[![Donate via PayPal](https://img.shields.io/badge/Donate-PayPal-blue.svg?style=for-the-badge&logo=paypal)](https://www.paypal.me/cyberjunkynl/)
[![Sponsor on GitHub](https://img.shields.io/badge/Sponsor-GitHub-red.svg?style=for-the-badge&logo=github)](https://github.com/sponsors/cyberjunky)

**Why Support?**

- Keeps the project actively maintained
- Enables faster bug fixes and new features
- Supports testing infrastructure and CI/CD
- Shows appreciation for development time

Every contribution, no matter the size, makes a difference and is greatly appreciated! 🙏

## Community

Questions, ideas or just want to chat? Join The Junkyard on Discord:

<a href="https://discord.gg/hUBQxRhJCU">
  <img src="https://raw.githubusercontent.com/cyberjunky/cyberjunky/main/assets/junkyard-discord.svg"
       alt="Join The Junkyard on Discord" width="600">
</a>

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

---

[releases-shield]: https://img.shields.io/github/release/cyberjunky/home-assistant-p2000.svg?style=for-the-badge
[releases]: https://github.com/cyberjunky/home-assistant-p2000/releases
[commits-shield]: https://img.shields.io/github/commit-activity/y/cyberjunky/home-assistant-p2000.svg?style=for-the-badge
[commits]: https://github.com/cyberjunky/home-assistant-p2000/commits/master
[license-shield]: https://img.shields.io/github/license/cyberjunky/home-assistant-p2000.svg?style=for-the-badge
[maintenance-shield]: https://img.shields.io/badge/maintainer-cyberjunky-blue.svg?style=for-the-badge
