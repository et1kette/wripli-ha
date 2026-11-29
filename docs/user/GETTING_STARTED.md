# Getting Started with Wripli

This guide will help you install and set up the Wripli custom integration for Home Assistant.

## Prerequisites

- Home Assistant 2026.11.0 or newer
- A Wripli account with at least one system, and internet access from Home Assistant to [wripli.com](https://wripli.com/)

## Installation

### Via the Marketplace (recommended)

1. Go to **Settings** → **Marketplace**
2. Add this repository as a custom repository: `https://github.com/et1kette/wripli-ha`, category "Integration". The Marketplace asks you to connect a GitHub account for repositories outside its catalog.
3. Open "Wripli" and click "Download"

A restart is not needed for the first installation; updates and removal ask for one.

### Via HACS (only if this integration supports Home Assistant before 2026.11)

1. Open HACS in your Home Assistant instance
2. Click the three dots in the top right corner
3. Select "Custom repositories"
4. Add this repository URL: `https://github.com/et1kette/wripli-ha`
5. Set category to "Integration"
6. Click "Add"
7. Find "Wripli" in the list and click "Download"
8. Restart Home Assistant

### Manual Installation

1. Download the latest release from the [releases page](https://github.com/et1kette/wripli-ha/releases)
2. Extract the `wripli` folder from the archive
3. Copy it to `custom_components/wripli/` in your Home Assistant configuration directory
4. Restart Home Assistant

## Initial Setup

After installation, add the integration:

1. Go to **Settings** → **Devices & Services**
2. Click **+ Add Integration**
3. Search for "Wripli"
4. Follow the configuration steps:

Enter the account you use in the Wripli app or on wripli.com:

- **Email:** the email address you sign in to Wripli with
- **Password:** your Wripli password

Click **Submit**. The integration signs in to check the details, then adds every system on the account.

## What Gets Created

### Devices

Each water treatment system on your Wripli account becomes a device, named as in the Wripli portal, with its model
and a link to wripli.com.

### Entities

For a system named "Home":

#### Sensors

- `sensor.home_current_flow` - current flow, in gallons per minute
- `sensor.home_water_used_today` - gallons used today, updated hourly by the portal
- `sensor.home_peak_flow_last_7_days` - the highest flow of the past week
- `sensor.home_capacity_remaining` - gallons left before the next regeneration
- `sensor.home_days_until_regeneration` - the portal's countdown to the next regeneration
- `sensor.home_errors` - the number of errors the portal reports (diagnostic)
- `sensor.home_wifi_network` - the WiFi network the system uses (diagnostic, disabled by default)

#### Binary Sensor

- `binary_sensor.home_problem` - on while the portal reports errors

#### Switch

- `switch.home_vacation_mode` - vacation mode

#### Buttons

- `button.home_regenerate_now` - start a regeneration immediately
- `button.home_silence_alarms` - silence the system's alarms

## First Steps

Add the entities to a dashboard (**Edit Dashboard** → **Add Card** → **Entities**), and see
[EXAMPLES.md](./EXAMPLES.md) for automations such as a problem notification or a night-time leak warning.

## Troubleshooting

### Connection Failed

If setup fails:

1. Sign in at [wripli.com](https://wripli.com/) with the same email address and password
2. Check that Home Assistant can reach the internet
3. Check Home Assistant logs for detailed error messages

### Entities Not Updating

If entities show "Unavailable" or don't update:

1. Check that your system shows current values at [wripli.com](https://wripli.com/)
2. If Home Assistant asks you to sign in again, enter your current Wripli password
3. Review logs: **Settings** → **System** → **Logs**
4. Try reloading the integration

### Debug Logging

Enable debug logging to troubleshoot issues:

```yaml
logger:
  default: warning
  logs:
    custom_components.wripli: debug
```

Add this to `configuration.yaml`, restart, and reproduce the issue. Check logs for detailed information.

## Next Steps

- See [CONFIGURATION.md](./CONFIGURATION.md) for detailed configuration options
- See [EXAMPLES.md](./EXAMPLES.md) for more automation examples
- Report issues at [GitHub Issues](https://github.com/et1kette/wripli-ha/issues)

## Support

For help and discussion:

- [GitHub Discussions](https://github.com/et1kette/wripli-ha/discussions)
- [Home Assistant Community Forum](https://community.home-assistant.io/)
