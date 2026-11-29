"""Tests for signing in to the portal and recovering from an expired session."""

from collections.abc import Callable
from http import HTTPStatus
from typing import Any

import pytest
from pytest_homeassistant.common import MockConfigEntry, load_fixture
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker, AiohttpClientMockResponse
from yarl import URL

from custom_components.wripli.api.client import BASE_URL, DASHBOARD_PATH, LOGIN_PATH
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.core import HomeAssistant

LOGIN_REDIRECT = {"Location": f"{LOGIN_PATH}?ReturnUrl=%2Fhome%2FCUST"}


async def _setup(hass: HomeAssistant, config_entry: MockConfigEntry) -> None:
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()


@pytest.mark.usefixtures("init_integration")
async def test_login_posts_the_form_with_its_token(portal_calls: Callable[[str, str], list[Any]]) -> None:
    """The login sends the email, the password and the token the login page handed out."""
    assert portal_calls("POST", LOGIN_PATH) == [
        {
            "__RequestVerificationToken": "test-verification-token",
            "IsMobile": "False",
            "Email": "owner@example.com",
            "Password": "secret",
        }
    ]


async def test_expired_session_signs_in_again(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_portal: Callable[..., None],
    portal_calls: Callable[[str, str], list[Any]],
    config_entry: MockConfigEntry,
) -> None:
    """A request sent back to the login page signs in once more and is repeated, without a reauth prompt."""
    answers = iter([HTTPStatus.FOUND])

    async def dashboard(method: str, url: URL, data: object) -> AiohttpClientMockResponse:
        if next(answers, HTTPStatus.OK) == HTTPStatus.FOUND:
            return AiohttpClientMockResponse(method, url, status=HTTPStatus.FOUND, headers=LOGIN_REDIRECT)
        return AiohttpClientMockResponse(method, url, text=load_fixture("dashboard.html"))

    aioclient_mock.get(f"{BASE_URL}{DASHBOARD_PATH}", side_effect=dashboard)
    mock_portal()
    await _setup(hass, config_entry)

    assert config_entry.state is ConfigEntryState.LOADED
    assert len(portal_calls("POST", LOGIN_PATH)) == 2
    assert hass.states.get("sensor.test_house_water_used_today").state == "44.0"


@pytest.mark.parametrize(
    ("login", "dashboard_status"),
    [
        pytest.param({"status": HTTPStatus.OK, "text": "login.html"}, HTTPStatus.OK, id="wrong_password"),
        pytest.param({"status": HTTPStatus.FOUND, "headers": {"Location": "/"}}, HTTPStatus.FOUND, id="never_sticks"),
    ],
)
async def test_rejected_login_starts_reauth(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_portal: Callable[..., None],
    config_entry: MockConfigEntry,
    login: dict[str, Any],
    dashboard_status: HTTPStatus,
) -> None:
    """A password the portal rejects, or a session it never accepts, stops setup and asks the user to sign in."""
    page = login.pop("text", None)
    aioclient_mock.post(f"{BASE_URL}{LOGIN_PATH}", text=load_fixture(page) if page else None, **login)
    aioclient_mock.get(f"{BASE_URL}{DASHBOARD_PATH}", status=dashboard_status, headers=LOGIN_REDIRECT)
    mock_portal()
    await _setup(hass, config_entry)

    assert config_entry.state is ConfigEntryState.SETUP_ERROR
    assert len(list(config_entry.async_get_active_flows(hass, {SOURCE_REAUTH}))) == 1


async def test_changed_portal_page_retries_setup(
    hass: HomeAssistant,
    mock_portal: Callable[..., None],
    config_entry: MockConfigEntry,
) -> None:
    """A dashboard without the values the client reads is a temporary failure, never a wrong value."""
    mock_portal(dashboard='<script>var names = ["x"];var macids = ["AABBCCDDEEFF"];</script>')
    await _setup(hass, config_entry)

    assert config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_later_update_loads_the_dashboard_once(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
    portal_calls: Callable[[str, str], list[Any]],
) -> None:
    """Once a device is known, its own dashboard page also gives the device list, so the page is fetched once."""
    aioclient_mock.mock_calls.clear()
    await init_integration.runtime_data.coordinator.async_refresh()

    assert len(portal_calls("GET", DASHBOARD_PATH)) == 1
