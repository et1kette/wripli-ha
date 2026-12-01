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


async def test_diagnostics_compare_the_tile_with_the_table_without_the_daily_routine(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    init_integration: MockConfigEntry,
) -> None:
    """The day's total from the table sits next to the tile's value; the hour-by-hour use, which shows when someone is
    at home, is redacted."""
    device = (await get_diagnostics_for_config_entry(hass, hass_client, init_integration))["coordinator"]["devices"][0]

    assert device["water_used_today"] == 44.0
    assert device["tile_water_used_today"] == 44.0
    assert device["usage_date"]
    assert device["hourly_usage"] == "**REDACTED**"
