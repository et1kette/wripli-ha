---
id: 20261203-dashboard-only-required
status: accepted
supersedes: 20261129-own-portal-client
rule: .agents/instructions/wripli.api.instructions.md
---

# Read the Wripli web portal with an own client, requiring only the dashboard

## Context

Water-Right publishes no API for Wripli, and no library exists for it; the one interface is the web portal at
`wripli.com`, which [20261129-own-portal-client](20261129-own-portal-client.md) chose to read with an own client. On 3
December the portal's per-device helper endpoints — vacation status and the WiFi network — and the hourly usage table
hung for minutes while the dashboard still answered. Since any failed request failed the whole update, every entity
went unavailable for hours.

## Decision

An own client in `api/` still signs in through the login form, reads the dashboard HTML by the element ids its scripts
address, reads vacation mode, the WiFi network and the hourly usage table from the portal's helper endpoints, and posts
the same forms the page's buttons send, with one session per config entry and a poll every five minutes.

Only the dashboard is required. Each helper request that fails, times out or answers in a shape the parser does not
recognise leaves its own value unknown and warns once; a rate limit or a rejected sign-in still fails the whole update.

## Consequences

- A redesign of the portal can break the integration without warning. The parser still raises rather than guess: a
  changed dashboard shows up as unavailable entities and a retrying setup, a changed helper endpoint as that one value
  unknown, never as a wrong reading.
- The tests run against hand-written copies of the pages, and prove the parser matches those copies, not the live
  portal.
- Delay or cancel regeneration stays out: the portal does not offer it to a consumer account.
