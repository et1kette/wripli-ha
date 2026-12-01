---
id: 20261201-live-connection-push
status: accepted
rule: .agents/instructions/wripli.api.instructions.md
---

# Take current flow and capacity from the portal's live connection, kept open

## Context

The dashboard page renders current flow and capacity remaining from the device's last stored report, which was hours
old in practice: Home Assistant showed 702 gallons of capacity while the portal's page, a few seconds after loading,
showed 226. The page gets the live values from the portal's ASP.NET SignalR 2 hub (`valveupdate`): it sends `CheckIn`
with the device's MAC address, and the device then pushes `updateValveInfo` (MAC, flow, capacity, WiFi signal) every
few seconds, between the hub's keep-alives. A flow sampled every five minutes also misses short use entirely, such as a
toilet refill. [20261129-own-portal-client](20261129-own-portal-client.md) had left SignalR for later.

## Decision

The client keeps one live connection per account open for as long as the config entry is loaded, over the server-sent
events transport the portal's page uses, through the session that already holds the login. It checks every device in
every minute, as the portal's page script does — on the developer's device, a single CheckIn gave reports for about
two minutes only — and hands each report to the coordinator, which updates the entities without restarting the
five-minute update. A dropped or quiet connection is replaced after a delay that doubles up to five minutes.

The protocol is spoken directly — negotiate, connect, start, send, abort — rather than through a library: no
maintained Python library speaks the pre-Core SignalR protocol, and this use needs five plain HTTP requests.

## Consequences

- Flow and capacity change within seconds. Everything else still comes from the five-minute update, so the
  integration stays `cloud_polling`.
- While no report is recent, flow and capacity are unknown. The dashboard's values are never shown: hours old, they
  put a spike into the history on every restart. Setup waits up to ten seconds for the first report, so a normal
  start has no gap either.
- A reported capacity of 0 shows only after three reports in a row: single 0s between normal values were seen on the
  developer's device, while a real 0 (regeneration due) lasts.
- One long-lived request per account stays open against the portal.
- Tests do not start the connection unless they ask for it: it never ends, so a test waiting for every background
  task would hang.
