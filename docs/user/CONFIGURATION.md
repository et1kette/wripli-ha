# Configuration Reference

This document describes everything you can configure in the Wripli custom integration.

## Integration Configuration

### Initial Setup

The integration asks for the account you use in the Wripli app or on [wripli.com](https://wripli.com/):

| Option       | Type   | Required | Description                                  |
| ------------ | ------ | -------- | -------------------------------------------- |
| **Email**    | string | Yes      | The email address you sign in to Wripli with |
| **Password** | string | Yes      | Your Wripli password                         |

Every system on the account is added as its own device. There are no further options.

### Changing the Password

1. Go to **Settings** → **Devices & Services**
2. Find "Wripli"
3. Click the **3 dots menu** → **Reconfigure**
4. Enter the new password and click **Submit**

To use a different Wripli account, add the integration a second time with that account's email address. One account
can be added only once.

## Entity Configuration

### Entity Customization

1. Go to **Settings** → **Devices & Services** → **Entities**
2. Find and click the entity
3. Click the settings icon
4. Change the entity ID, name, icon or area

### Disabling Entities

If you don't need certain entities:

1. Go to **Settings** → **Devices & Services** → **Entities**
2. Find the entity
3. Click it, then click the **Settings** icon
4. Toggle **Enable entity** off

The **WiFi network** sensor starts disabled; enable it the same way if you want it.

## Services

### `wripli.refresh_data`

Fetch the current state of every system on the account immediately instead of waiting for the next poll.

**Service data:**

| Parameter         | Type   | Required | Description                   |
| ----------------- | ------ | -------- | ----------------------------- |
| `config_entry_id` | string | Yes      | The Wripli account to refresh |

The action returns `refreshed_at`, `success` and `device_count`, so an automation can react to whether the refresh
actually produced data.

**Example:**

```yaml
action: wripli.refresh_data
data:
  config_entry_id: 01JG3T2Q6Z9K4V8P0N5R7X2M1A
```

## Polling Behavior

The integration reads the Wripli portal every five minutes; the interval is not configurable. The portal itself
updates **Water used today** only once an hour. To fetch the current state sooner, call the `refresh_data` action.

**Current flow** and **Capacity remaining** come from the system itself, every few seconds: the integration keeps the
portal's live connection open, as the portal's page does while you look at it, asks the system to report every
minute, and shows each report as it arrives.
While that connection is down — the system is offline, for example — both show as unknown rather than the values the
portal last stored, which can be hours out of date; the integration keeps reconnecting, and the log says so once.
The system now and then reports a capacity of 0 for a single report; **Capacity remaining** shows 0 only once three
reports in a row say so and an update started after the first of them reached the system, and keeps the previous value
until then; the first 0 starts that update at once. While the portal cannot reach the system it relays a placeholder 0
every few seconds; those reports never count, and the entities show as unavailable instead.

**Water used today** is the sum of the portal's hourly usage table, which publishes each hour about 15–20 minutes after
it ends. Until 00:45 the sensor keeps showing yesterday's total, so the last hour before midnight is not lost; it then
starts again from zero. Because each hour arrives late, water used between 11pm and midnight appears in the next day's
bar on the energy dashboard. "Today" follows the time zone set in Home Assistant, so it should be the time zone the
water treatment system is in.

The table now and then claims water nobody used, or briefly falls back, and the energy dashboard would count both as
real use. The integration therefore checks the table against **Capacity remaining**, which falls by exactly the water
used: a total above what capacity has metered since midnight, or below the value already shown, keeps the value
already shown until the two agree again. Hours can reach the table several hours late in the morning; the sensor
catches up as soon as they do.

## Diagnostic Data

1. Go to **Settings** → **Devices & Services**
2. Find "Wripli"
3. Click the **3 dots menu** → **Download diagnostics**

The download holds the readings of each system and the state of the last update. Your email address, password, the
systems' MAC addresses, their names (usually your street address) and the WiFi network name are replaced by
`**REDACTED**`. Review the file before sharing it anyway.

## Troubleshooting Configuration

### Setup Says the Email Address or Password Is Wrong

Sign in at [wripli.com](https://wripli.com/) with the same details. If that works, open an issue: the portal's login
may have changed.

### The Integration Fails to Load

1. Check that [wripli.com](https://wripli.com/) is reachable from your network
2. Check the Home Assistant log for messages from `custom_components.wripli`
3. Download the diagnostics and attach them to an issue

## Related Documentation

- [Getting Started](./GETTING_STARTED.md) - Installation and initial setup
- [Examples](./EXAMPLES.md) - Automation and dashboard examples
- [GitHub Issues](https://github.com/et1kette/wripli-ha/issues) - Report problems
