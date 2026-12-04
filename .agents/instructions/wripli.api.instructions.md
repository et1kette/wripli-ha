---
name: "Wripli portal client"
description: "How the client talks to wripli.com, and the traps found while reading the portal"
applyTo: "custom_components/wripli/api/**, custom_components/wripli/coordinator/water_usage.py, tests/test_client.py, tests/test_water_usage.py, tests/fixtures/**"
paths:
  - "custom_components/wripli/api/**"
  - "custom_components/wripli/coordinator/water_usage.py"
  - "tests/test_client.py"
  - "tests/test_water_usage.py"
  - "tests/fixtures/**"
---

# Wripli portal client

The client reads the `wripli.com` web portal; there is no other API. What the portal answers is recorded in the
decision below — read it before changing how the client signs in or which page it reads.

- **Read values by the element ids the portal's own scripts use**, in `api/parser.py` only. When a value cannot be
  found, return `None` for that field; when none of them can, raise `WripliApiClientParseError`. Never guess a value from
  surrounding text.
- **A device out of reach fails the whole update.** Vacation status and the WiFi network are asked of the device
  itself; when either fails, the dashboard and live values are the portal's leftovers, not readings. Only the hourly
  table goes through `_hourly_usage_if_delivered`, because it lags hours behind a device in reach. A new per-device request is required
  unless it is known to lag the same way.
- **Never follow redirects** (`allow_redirects=False`). A redirect to `/Account/Login` is the only reliable sign that
  the session expired; `_request` signs in once more and repeats the request.
- **Never send `X-Requested-With: XMLHttpRequest`.** With that header the portal answers an expired session with an
  empty `200` instead of the redirect, which is indistinguishable from a command that succeeded.
- **One session per config entry**, from `async_create_clientsession`: the login lives in its cookie jar. The config
  flow's throwaway session is created with `auto_cleanup=False` and released with `detach()`, never `close()`.
- **Commands post the form the portal's button sends**, field for field; check the page's script before adding one.
  Only actions the portal shows a consumer account belong here — the dealer view's soft reset and alarm-time reset do
  not.
- **Water used comes from the hourly usage table, never the dashboard's "used today" tile.** For about fifteen minutes
  after 8am the tile shows the total of an earlier day, and a `total_increasing` sensor counts that jump and the fall
  back as real use. The table carries its date in its element id; a table for another day is a parse error.
- **The table's total reaches the sensor only as far as capacity remaining backs it up.** The table itself sometimes
  claims water nobody used, so `coordinator/water_usage.py` sums the capacity falls since local midnight and holds a
  total above that, or below the value shown, until they agree. Hours can arrive hours late, so the meter counts from
  midnight rather than from the last accepted value, and it is saved across restarts.
- **Current flow and capacity come from the live connection, not the dashboard's tiles.** The page renders both from
  the device's last report, hours old at times. `api/live.py` keeps the portal's SignalR 2 hub open and sends
  `CheckIn` every minute, as the portal's page script does; after a single `CheckIn` the device pushes
  `updateValveInfo` every few seconds for only about two minutes. Without a recent report both are unknown — never the tiles' values, which were 702 gallons where the
  device reported 224.
- **Pushed values reach the entities through `async_update_listeners()`, never `async_set_updated_data()`.** The latter
  restarts the update interval on every call, and with a report every few seconds the regular update would never run.
- **Test pages are written by hand.** A saved portal page holds the owner's name, address, phone number, email and
  MAC address; copy its structure into `tests/fixtures/` with made-up values, never the file itself.

Source: docs/development/decisions/20261203-hourly-table-optional.md
Source: docs/development/decisions/20261201-live-connection-push.md
