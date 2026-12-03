---
id: 20261203-hourly-table-optional
status: accepted
supersedes: 20261129-own-portal-client
rule: .agents/instructions/wripli.api.instructions.md
---

# Read the Wripli web portal with an own client; only the hourly usage table is optional

## Context

Water-Right publishes no API for Wripli, and no library exists for it; the one interface is the web portal at
`wripli.com`, which [20261129-own-portal-client](20261129-own-portal-client.md) chose to read with an own client. On 3
December the portal's per-device helper endpoints — vacation status and the WiFi network — and the hourly usage table
hung for minutes while the dashboard still answered. Meanwhile the live connection relayed placeholder reports —
capacity 0, flow 0 — every five seconds: the portal had nothing current from the device, and the dashboard showed its
leftovers. The hourly usage table, by contrast, often lags hours behind a device that reports normally.

## Decision

An own client in `api/` still signs in through the login form, reads the dashboard HTML by the element ids its scripts
address, reads vacation mode, the WiFi network and the hourly usage table from the portal's helper endpoints, and posts
the same forms the page's buttons send, with one session per config entry and a poll every five minutes.

Vacation mode and the WiFi network are asked of the device itself, so either one failing means the device is out of
reach: the whole update fails and every entity goes unavailable rather than show the portal's leftovers. Only the
hourly usage table is optional; when the portal does not deliver it, the water used is unknown and a warning is logged
once. The dashboard, slow while the portal struggles, gets 60 seconds instead of the usual limit.

## Consequences

- A redesign of the portal can break the integration without warning. The parser still raises rather than guess: a
  changed dashboard or helper endpoint shows up as unavailable entities and a retrying setup, a changed hourly table
  as the water used unknown, never as a wrong reading.
- The tests run against hand-written copies of the pages, and prove the parser matches those copies, not the live
  portal.
- Delay or cancel regeneration stays out: the portal does not offer it to a consumer account.
