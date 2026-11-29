"""Shared fixtures for the wripli tests."""

from collections.abc import Callable, Generator
import functools
import logging
from typing import Any

import pytest
from pytest_homeassistant.common import MockConfigEntry, load_fixture
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

from custom_components.wripli.api.client import (
    BASE_URL,
    DASHBOARD_PATH,
    LOGIN_PATH,
    MANUAL_REGEN_PATH,
    SET_VACATION_PATH,
    SILENCE_ALARMS_PATH,
    SSID_PATH,
    VACATION_STATUS_PATH,
)
from custom_components.wripli.const import DOMAIN
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import HomeAssistant
from homeassistant.util.unit_system import US_CUSTOMARY_SYSTEM

EMAIL = "owner@example.com"


def _answer_portal(aioclient_mock: AiohttpClientMocker, *, dashboard: str | None = None) -> None:
    """Answer every portal request the way a working account is answered."""
    aioclient_mock.get(f"{BASE_URL}{LOGIN_PATH}", text=load_fixture("login.html"))
    aioclient_mock.post(f"{BASE_URL}{LOGIN_PATH}", status=302, headers={"Location": "/"})
    aioclient_mock.get(f"{BASE_URL}{DASHBOARD_PATH}", text=dashboard or load_fixture("dashboard.html"))
    aioclient_mock.get(f"{BASE_URL}{VACATION_STATUS_PATH}", json={"onVacation": False})
    aioclient_mock.get(f"{BASE_URL}{SSID_PATH}", text="ExampleNet")
    aioclient_mock.post(f"{BASE_URL}{SET_VACATION_PATH}", json={"success": True})
    aioclient_mock.post(f"{BASE_URL}{MANUAL_REGEN_PATH}", text="")
    aioclient_mock.post(f"{BASE_URL}{SILENCE_ALARMS_PATH}", text="")


@pytest.fixture
def mock_portal(aioclient_mock: AiohttpClientMocker) -> Callable[..., None]:
    """
    Return a function that registers the answers of a working account; `dashboard=` replaces the dashboard page.

    Answers registered before it win, so a test registers its exception first and then calls this for the rest.

    Returns:
        The function.

    """
    return functools.partial(_answer_portal, aioclient_mock)


@pytest.fixture
def portal_calls(aioclient_mock: AiohttpClientMocker) -> Callable[[str, str], list[Any]]:
    """
    Return a function listing the form data of every request sent with one method to one portal path.

    Returns:
        The function.

    """

    def calls(method: str, path: str) -> list[Any]:
        return [data for sent, url, data, _ in aioclient_mock.mock_calls if sent.upper() == method and url.path == path]

    return calls


@pytest.fixture(autouse=True)
def us_customary_units(hass: HomeAssistant) -> None:
    """Show the portal's US units unconverted, so a test reads the values the dashboard shows."""
    hass.config.units = US_CUSTOMARY_SYSTEM


@pytest.fixture(autouse=True)
def fail_on_deprecation_report(caplog: pytest.LogCaptureFixture) -> Generator[None]:
    """Fail a test when Home Assistant logs a deprecation this integration caused."""
    yield
    reports = [
        message
        for record in [*caplog.get_records("setup"), *caplog.get_records("call")]
        if record.levelno >= logging.WARNING
        and DOMAIN in (message := record.getMessage())
        and message.startswith(("Detected that custom integration", "The deprecated"))
    ]
    assert not reports, "\n".join(reports)


@pytest.fixture
def mock_api(aioclient_mock: AiohttpClientMocker) -> AiohttpClientMocker:
    """
    Answer the portal's HTTP requests, keeping the client and its page parsing under test.

    Returns:
        The mocker, so a test can replace an answer after clearing it.

    """
    _answer_portal(aioclient_mock)
    return aioclient_mock


@pytest.fixture
def config_entry() -> MockConfigEntry:
    """Return a config entry for this integration."""
    return MockConfigEntry(
        domain=DOMAIN,
        title=EMAIL,
        data={CONF_EMAIL: EMAIL, CONF_PASSWORD: "secret"},
    )


@pytest.fixture
async def init_integration(
    hass: HomeAssistant,
    mock_api: AiohttpClientMocker,
    config_entry: MockConfigEntry,
) -> MockConfigEntry:
    """
    Set up the integration from a config entry.

    Returns:
        The config entry, now loaded.

    """
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    return config_entry
