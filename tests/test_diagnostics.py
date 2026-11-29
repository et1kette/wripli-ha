"""Tests that diagnostics never hand out the account's credentials or personal details."""

import json

from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.components.diagnostics import get_diagnostics_for_config_entry
from pytest_homeassistant.typing import ClientSessionGenerator

from homeassistant.core import HomeAssistant

EMAIL = "owner@example.com"
MAC = "AABBCCDDEEFF"


async def test_diagnostics_redact_personal_details(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    init_integration: MockConfigEntry,
) -> None:
    """Email, password, MAC address, device name and WiFi network are redacted; the readings are kept."""
    diagnostics = await get_diagnostics_for_config_entry(hass, hass_client, init_integration)
    text = json.dumps(diagnostics)

    for secret in (EMAIL, "secret", MAC, "Test House", "ExampleNet"):
        assert secret not in text
    assert diagnostics["coordinator"]["devices"][0]["water_used_today"] == 44.0
