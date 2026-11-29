"""Tests for how the integration handles a rate limit."""

from collections.abc import Callable
from datetime import timedelta
from typing import Any

from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

from custom_components.wripli.api.client import BASE_URL, DASHBOARD_PATH, DEFAULT_RETRY_AFTER
from custom_components.wripli.coordinator.base import MIN_RETRY_AFTER, UPDATE_INTERVAL
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant

ENTITY_ID = "sensor.test_house_water_used_today"


async def _tick(hass: HomeAssistant, freezer: FrozenDateTimeFactory, delta: timedelta) -> None:
    freezer.tick(delta)
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)


@pytest.mark.parametrize(
    ("headers", "wait"),
    [
        ({"Retry-After": "120"}, 120),
        ({}, DEFAULT_RETRY_AFTER),
        ({"Retry-After": "Wed, 21 Oct 2026 07:28:00 GMT"}, DEFAULT_RETRY_AFTER),
        ({"Retry-After": "0"}, MIN_RETRY_AFTER),
        ({"Retry-After": "99999999"}, UPDATE_INTERVAL.total_seconds()),
    ],
)
async def test_rate_limit_delays_the_next_refresh(
    hass: HomeAssistant,
    mock_api: AiohttpClientMocker,
    mock_portal: Callable[..., None],
    portal_calls: Callable[[str, str], list[Any]],
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    headers: dict[str, str],
    wait: float,
) -> None:
    """After a 429 the next poll waits as long as the portal asked, within ten seconds and the usual interval."""
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    mock_api.clear_requests()
    mock_api.get(f"{BASE_URL}{DASHBOARD_PATH}", status=429, headers=headers)
    await _tick(hass, freezer, UPDATE_INTERVAL)
    assert hass.states.get(ENTITY_ID).state == STATE_UNAVAILABLE

    mock_api.clear_requests()
    mock_portal()
    await _tick(hass, freezer, timedelta(seconds=wait - 10))
    assert portal_calls("GET", DASHBOARD_PATH) == []

    await _tick(hass, freezer, timedelta(seconds=11))
    assert portal_calls("GET", DASHBOARD_PATH)
    assert hass.states.get(ENTITY_ID).state != STATE_UNAVAILABLE
