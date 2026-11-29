---
id: 20261129-own-portal-client
status: accepted
rule: .agents/instructions/wripli.api.instructions.md
---

# Read the Wripli web portal with an own client, polling every five minutes

## Context

Water-Right publishes no API for Wripli, and no library or Home Assistant integration exists for it. The devices talk
only to the vendor's cloud and expose nothing on the local network. The one interface is the web portal at
`wripli.com`: an ASP.NET site that signs in through an HTML form, keeps the session in a cookie and renders the
dashboard values into the page. A few helper endpoints answer JSON or plain text, and a classic ASP.NET SignalR hub
pushes the current flow, the remaining capacity and the WiFi signal while a page is open.

## Decision

An own client in `api/` signs in through the login form and reads the same pages and endpoints the portal's own scripts
use: the dashboard HTML for the readings, by the element ids its scripts address, and the helper endpoints for
vacation mode and the WiFi network. Commands post the same forms the page's buttons send. Every config entry gets its
own session, so two accounts never share a cookie. The coordinator polls every five minutes.

Push through SignalR is left for later. The protocol is the pre-Core one, which no maintained Python library speaks,
and it carries only three of the values; polling gets every value with far less to break.

## Consequences

- A redesign of the portal can break the integration without warning. The parser raises rather than guess, so a
  changed page shows up as unavailable entities and a retrying setup, never as wrong readings.
- The tests run against hand-written copies of the pages. They prove the parser matches those copies, not that the
  live portal still looks like them.
- Delay or cancel regeneration stays out: the portal does not offer it to a consumer account and does not report its
  state.
