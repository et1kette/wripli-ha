"""Tests for signing in to the portal, recovering from an expired session, and reading the water used."""

from collections.abc import Callable
from datetime import date, datetime
from http import HTTPStatus
import logging
from typing import Any

from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant.common import MockConfigEntry, load_fixture
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker, AiohttpClientMockResponse
from yarl import URL

from custom_components.wripli.api import WripliApiClientParseError
from custom_components.wripli.api.client import (
    BASE_URL,
    DASHBOARD_PATH,
    HOURLY_USAGE_PATH,
    LOGIN_PATH,
    SSID_PATH,
    VACATION_STATUS_PATH,
)
from custom_components.wripli.api.parser import HOURS_PER_DAY, parse_hourly_usage
from custom_components.wripli.const import DOMAIN
from custom_components.wripli.service_actions import SERVICE_REFRESH_DATA
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.const import ATTR_CONFIG_ENTRY_ID, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

LOGIN_REDIRECT = {"Location": f"{LOGIN_PATH}?ReturnUrl=%2Fhome%2FCUST"}
ENTITY_ID = "sensor.test_house_water_used_today"
DAY = date(2026, 12, 1)
HOURLY_URL = f"{BASE_URL}{HOURLY_USAGE_PATH}"
VACATION_URL = f"{BASE_URL}{VACATION_STATUS_PATH}"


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


def test_hourly_usage_reads_every_hour_midnight_first(hourly_usage_page: Callable[..., str]) -> None:
    """The table gives one value per hour, in order, and hours not reported yet read 0."""
    hours = parse_hourly_usage(hourly_usage_page(DAY), DAY)

    assert len(hours) == HOURS_PER_DAY
    assert hours[:9] == (2, 0, 0, 0, 0, 3, 5, 14, 12)
    assert hours[12:] == (0,) * 12
    assert sum(hours) == 44


@pytest.mark.parametrize(
    ("day", "cell", "replacement"),
    [
        pytest.param(date(2026, 11, 27), "", "", id="another_day"),
        pytest.param(DAY, "<td>14</td>", "", id="hour_missing"),
        pytest.param(DAY, "<td>14</td>", "<td>-</td>", id="not_a_number"),
    ],
)
def test_hourly_usage_rejects_a_table_it_cannot_trust(
    hourly_usage_page: Callable[..., str], day: date, cell: str, replacement: str
) -> None:
    """A table for another day, or one without a number for every hour, is never read as the day's usage."""
    page = hourly_usage_page(day)
    with pytest.raises(WripliApiClientParseError):
        parse_hourly_usage(page.replace(cell, replacement) if cell else page, DAY)


def test_hourly_usage_rejects_an_empty_answer() -> None:
    """An empty answer is not a day without use."""
    with pytest.raises(WripliApiClientParseError):
        parse_hourly_usage("", DAY)


async def test_water_used_comes_from_the_hourly_table(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_portal: Callable[..., None],
    config_entry: MockConfigEntry,
    caplog: pytest.LogCaptureFixture,
    hourly_usage_answer: Callable[..., Any],
) -> None:
    """
    The dashboard tile's wrong value after 8am never reaches the sensor.

    For about fifteen minutes after 8am the portal's tile shows the total of an earlier day — 313 gallons when the
    morning's use was 29 — and Home Assistant counted it as real use.
    """
    morning = [2, 0, 0, 0, 0, 3, 5, 14, 5, *[0] * 15]
    aioclient_mock.get(HOURLY_URL, side_effect=hourly_usage_answer(morning))
    mock_portal(dashboard=load_fixture("dashboard.html").replace(">44<", ">313<"))
    caplog.set_level(logging.DEBUG, logger="custom_components.wripli.api")
    await _setup(hass, config_entry)

    assert hass.states.get(ENTITY_ID).state == "29.0"
    assert "tile shows 313.0 gallons" in caplog.text
    assert "adds up to 29" in caplog.text


@pytest.mark.parametrize(
    ("local_time", "asked_for"),
    [
        pytest.param(datetime(2026, 12, 1, 23, 59), "12/1/2026", id="late_evening"),
        pytest.param(datetime(2026, 12, 2, 0, 44), "12/1/2026", id="before_last_hour_is_published"),
        pytest.param(datetime(2026, 12, 2, 0, 45), "12/2/2026", id="after_last_hour_is_published"),
        pytest.param(datetime(2026, 12, 2, 13, 0), "12/2/2026", id="afternoon"),
    ],
)
async def test_yesterday_is_read_until_its_last_hour_is_published(
    hass: HomeAssistant,
    mock_api: AiohttpClientMocker,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    local_time: datetime,
    asked_for: str,
) -> None:
    """Until 00:45 the water used is yesterday's, so its 11pm hour, published after midnight, is not lost."""
    freezer.move_to(local_time.replace(tzinfo=dt_util.get_default_time_zone()))
    await _setup(hass, config_entry)

    asked = [url.query["date"] for _, url, _, _ in mock_api.mock_calls if url.path == HOURLY_USAGE_PATH]
    assert asked == [asked_for]


async def test_hourly_table_for_another_day_leaves_only_the_water_used_unknown(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_portal: Callable[..., None],
    config_entry: MockConfigEntry,
    hourly_usage_page: Callable[..., str],
) -> None:
    """Another day's table never shows as today's use, and the device's other values stay available."""
    aioclient_mock.get(HOURLY_URL, text=hourly_usage_page(date(2020, 1, 1)))
    mock_portal()
    await _setup(hass, config_entry)

    assert config_entry.state is ConfigEntryState.LOADED
    assert hass.states.get(ENTITY_ID).state == STATE_UNKNOWN
    assert hass.states.get("sensor.test_house_days_until_regeneration").state == "11"


@pytest.mark.parametrize(
    "answer",
    [
        pytest.param({"status": HTTPStatus.INTERNAL_SERVER_ERROR}, id="error"),
        pytest.param({"exc": TimeoutError()}, id="timeout"),
    ],
)
async def test_missing_hourly_table_leaves_only_the_water_used_unknown(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_portal: Callable[..., None],
    config_entry: MockConfigEntry,
    answer: dict[str, Any],
) -> None:
    """The hourly table lags for hours while the device is in reach, so its absence leaves only the water used unknown."""
    aioclient_mock.get(HOURLY_URL, **answer)
    mock_portal()
    await _setup(hass, config_entry)

    assert config_entry.state is ConfigEntryState.LOADED
    assert hass.states.get(ENTITY_ID).state == STATE_UNKNOWN
    assert hass.states.get("sensor.test_house_days_until_regeneration").state == "11"


async def test_missing_hourly_table_is_logged_once_and_its_return_too(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_portal: Callable[..., None],
    config_entry: MockConfigEntry,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A table that keeps failing warns once, not on every poll, and says when the portal delivers it again."""
    aioclient_mock.get(HOURLY_URL, exc=TimeoutError())
    mock_portal()
    await _setup(hass, config_entry)
    await hass.services.async_call(
        DOMAIN, SERVICE_REFRESH_DATA, {ATTR_CONFIG_ENTRY_ID: config_entry.entry_id}, blocking=True
    )

    assert caplog.text.count("Water used today is unknown") == 1

    aioclient_mock.clear_requests()
    mock_portal()
    await hass.services.async_call(
        DOMAIN, SERVICE_REFRESH_DATA, {ATTR_CONFIG_ENTRY_ID: config_entry.entry_id}, blocking=True
    )
    await hass.async_block_till_done()

    assert "Water used today can be read again" in caplog.text
    assert hass.states.get(ENTITY_ID).state == "44.0"


@pytest.mark.parametrize(
    ("path", "answer"),
    [
        pytest.param(VACATION_STATUS_PATH, {"exc": TimeoutError()}, id="vacation_timeout"),
        pytest.param(VACATION_STATUS_PATH, {"json": {"other": 1}}, id="vacation_no_flag"),
        pytest.param(VACATION_STATUS_PATH, {"text": "<html>"}, id="vacation_no_json"),
        pytest.param(SSID_PATH, {"exc": TimeoutError()}, id="ssid_timeout"),
    ],
)
async def test_device_out_of_reach_retries_setup(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_portal: Callable[..., None],
    config_entry: MockConfigEntry,
    path: str,
    answer: dict[str, Any],
) -> None:
    """Without vacation mode or the WiFi network the device is out of reach, and the portal's other values are stale."""
    aioclient_mock.get(f"{BASE_URL}{path}", **answer)
    mock_portal()
    await _setup(hass, config_entry)

    assert config_entry.state is ConfigEntryState.SETUP_RETRY


@pytest.mark.usefixtures("entity_registry_enabled_by_default")
async def test_device_going_out_of_reach_makes_every_value_unavailable(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_portal: Callable[..., None],
    config_entry: MockConfigEntry,
) -> None:
    """Once the device stops answering, the dashboard's values go unavailable with the rest instead of staying stale."""
    mock_portal()
    await _setup(hass, config_entry)

    aioclient_mock.clear_requests()
    aioclient_mock.get(VACATION_URL, exc=TimeoutError())
    mock_portal()
    await hass.services.async_call(
        DOMAIN, SERVICE_REFRESH_DATA, {ATTR_CONFIG_ENTRY_ID: config_entry.entry_id}, blocking=True
    )

    for entity_id in ("sensor.test_house_days_until_regeneration", "switch.test_house_vacation_mode", ENTITY_ID):
        assert hass.states.get(entity_id).state == STATE_UNAVAILABLE


async def test_rate_limited_device_detail_retries_setup(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_portal: Callable[..., None],
    config_entry: MockConfigEntry,
) -> None:
    """A rate limit on a device detail still holds the whole update back, so the portal gets the wait it asked for."""
    aioclient_mock.get(VACATION_URL, status=HTTPStatus.TOO_MANY_REQUESTS)
    mock_portal()
    await _setup(hass, config_entry)

    assert config_entry.state is ConfigEntryState.SETUP_RETRY
