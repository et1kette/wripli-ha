"""Tests for current flow and capacity remaining, which the devices push over the portal's live connection."""

import asyncio
from collections.abc import Callable, Generator
from datetime import timedelta
import json
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_capture_events, async_fire_time_changed
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

from custom_components.wripli.api.client import BASE_URL, DASHBOARD_PATH, LOGIN_PATH, VACATION_STATUS_PATH
from custom_components.wripli.api.live import (
    ABORT_PATH,
    CHECK_IN_INTERVAL,
    CONNECT_PATH,
    NEGOTIATE_PATH,
    REPORT_TIMEOUT,
    SEND_PATH,
    WripliLiveConnection,
    _ConnectionEndedError,
)
from custom_components.wripli.api.parser import WripliLiveValues, parse_live_values
from custom_components.wripli.const import DOMAIN
from custom_components.wripli.coordinator.base import LIVE_REPORT_MAX_AGE, UPDATE_INTERVAL
from custom_components.wripli.service_actions import SERVICE_REFRESH_DATA
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.const import ATTR_CONFIG_ENTRY_ID, EVENT_STATE_CHANGED, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant

pytestmark = pytest.mark.usefixtures("live_connection", "short_first_report_wait")

MAC = "AABBCCDDEEFF"
OTHER_MAC = "112233445566"
FLOW = "sensor.test_house_current_flow"
CAPACITY = "sensor.test_house_capacity_remaining"
NO_RECONNECT_DELAY = patch("custom_components.wripli.api.live.RECONNECT_DELAY_MIN", 0)


@pytest.fixture
def short_first_report_wait() -> Generator[None]:
    """Keep setup from waiting the full FIRST_LIVE_REPORT_TIMEOUT where no report comes."""
    with patch("custom_components.wripli.coordinator.base.FIRST_LIVE_REPORT_TIMEOUT", 0.1):
        yield


def _report(mac: str, *arguments: object, method: str = "updateValveInfo") -> str:
    return json.dumps({"C": "d-1,0|A,0", "M": [{"H": "valveupdate", "M": method, "A": [mac, *arguments]}]})


async def _setup(hass: HomeAssistant, config_entry: MockConfigEntry) -> None:
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await _let_the_connection_run(hass)


async def _let_the_connection_run(hass: HomeAssistant) -> None:
    """Give the live connection's background task the loop turns its mocked requests need."""
    for _ in range(20):
        await asyncio.sleep(0)
    await hass.async_block_till_done()


async def test_pushed_report_shows_without_waiting_for_an_update(
    hass: HomeAssistant,
    mock_api: AiohttpClientMocker,
    config_entry: MockConfigEntry,
    portal_calls: Callable[[str, str], list[Any]],
) -> None:
    """Setup waits for the first report, so the entities start with it and never show a value from the page."""
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)

    assert hass.states.get(FLOW).state == "0.3"
    assert hass.states.get(CAPACITY).state == "226.0"
    assert portal_calls("POST", SEND_PATH)[0] == {
        "data": json.dumps({"H": "valveupdate", "M": "CheckIn", "A": [MAC], "I": 0})
    }


async def test_report_does_not_hold_off_the_regular_update(
    hass: HomeAssistant,
    mock_api: AiohttpClientMocker,
    config_entry: MockConfigEntry,
    portal_calls: Callable[[str, str], list[Any]],
    freezer: FrozenDateTimeFactory,
) -> None:
    """Reports arrive every few seconds; the update of every other value still runs on its interval."""
    await _setup(hass, config_entry)
    mock_api.mock_calls.clear()

    freezer.tick(UPDATE_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()

    assert len(portal_calls("GET", DASHBOARD_PATH)) == 1


async def test_dropped_connection_is_opened_again_and_stops_on_unload(
    hass: HomeAssistant,
    mock_api: AiohttpClientMocker,
    config_entry: MockConfigEntry,
    portal_calls: Callable[[str, str], list[Any]],
) -> None:
    """When the portal ends the stream a new connection is opened; unloading the entry stops it for good."""
    with NO_RECONNECT_DELAY:
        await _setup(hass, config_entry)

        assert len(portal_calls("GET", NEGOTIATE_PATH)) >= 2
        assert portal_calls("POST", ABORT_PATH)

        await hass.config_entries.async_unload(config_entry.entry_id)
        await hass.async_block_till_done()
        mock_api.mock_calls.clear()
        await _let_the_connection_run(hass)

    assert config_entry.state is ConfigEntryState.NOT_LOADED
    assert portal_calls("GET", NEGOTIATE_PATH) == []


@pytest.mark.parametrize(
    "stream",
    [
        pytest.param(["{}", '{"I":"0"}'], id="device_does_not_answer"),
        pytest.param([_report("112233445566", 9.9, 999, -40)], id="another_device_answers"),
        pytest.param([_report(MAC, "n/a", 226, -57)], id="flow_is_not_a_number"),
        pytest.param(["not json"], id="garbled"),
    ],
)
async def test_missing_report_leaves_flow_and_capacity_unknown(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_portal: Callable[..., None],
    config_entry: MockConfigEntry,
    live_stream: Callable[..., str],
    stream: list[str],
) -> None:
    """Without a usable report, flow and capacity are unknown, never the portal page's values from hours ago."""
    aioclient_mock.get(f"{BASE_URL}{CONNECT_PATH}", text=live_stream(*stream))
    mock_portal()
    await _setup(hass, config_entry)

    assert config_entry.state is ConfigEntryState.LOADED
    assert hass.states.get(FLOW).state == STATE_UNKNOWN
    assert hass.states.get(CAPACITY).state == STATE_UNKNOWN


@pytest.mark.parametrize(
    "negotiate",
    [
        pytest.param({"status": 500}, id="server_error"),
        pytest.param({"json": {"Url": "/signalr"}}, id="no_token"),
    ],
)
async def test_failed_negotiation_leaves_flow_unknown(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_portal: Callable[..., None],
    config_entry: MockConfigEntry,
    negotiate: dict[str, Any],
) -> None:
    """A live connection the portal does not open leaves flow unknown and the device's other values in place."""
    aioclient_mock.get(f"{BASE_URL}{NEGOTIATE_PATH}", **negotiate)
    mock_portal()
    await _setup(hass, config_entry)

    assert config_entry.state is ConfigEntryState.LOADED
    assert hass.states.get(FLOW).state == STATE_UNKNOWN
    assert hass.states.get("sensor.test_house_water_used_today").state == "44.0"


async def test_old_report_leaves_flow_and_capacity_unknown(
    hass: HomeAssistant,
    mock_api: AiohttpClientMocker,
    config_entry: MockConfigEntry,
) -> None:
    """A report older than LIVE_REPORT_MAX_AGE is not shown as current flow or capacity at the next update."""
    await _setup(hass, config_entry)
    assert hass.states.get(FLOW).state == "0.3"

    # Every report counts as old: the limit lies in the future.
    with patch("custom_components.wripli.coordinator.base.LIVE_REPORT_MAX_AGE", timedelta(seconds=-1)):
        await config_entry.runtime_data.coordinator.async_refresh()
        await hass.async_block_till_done()

    assert hass.states.get(FLOW).state == STATE_UNKNOWN
    assert hass.states.get(CAPACITY).state == STATE_UNKNOWN


async def test_rejected_sign_in_stops_the_connection(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_portal: Callable[..., None],
    config_entry: MockConfigEntry,
    portal_calls: Callable[[str, str], list[Any]],
) -> None:
    """When the portal keeps sending the connection to sign in, it stops instead of posting the password again."""
    with NO_RECONNECT_DELAY:
        aioclient_mock.get(f"{BASE_URL}{NEGOTIATE_PATH}", status=302, headers={"Location": f"{LOGIN_PATH}"})
        mock_portal()
        await _setup(hass, config_entry)
        await _let_the_connection_run(hass)

    # One attempt, signing in once more in between; a running loop would have asked again and again.
    assert len(portal_calls("GET", NEGOTIATE_PATH)) == 2


async def test_rejected_sign_in_asks_for_the_password_again(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_portal: Callable[..., None],
    config_entry: MockConfigEntry,
) -> None:
    """The stopped connection starts reauthentication itself; the regular update may not hit the same rejection."""
    aioclient_mock.get(f"{BASE_URL}{NEGOTIATE_PATH}", status=302, headers={"Location": f"{LOGIN_PATH}"})
    mock_portal()
    await _setup(hass, config_entry)

    assert len(list(config_entry.async_get_active_flows(hass, {SOURCE_REAUTH}))) == 1


async def test_overlong_line_opens_a_new_connection(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_portal: Callable[..., None],
    config_entry: MockConfigEntry,
    live_stream: Callable[..., str],
    portal_calls: Callable[[str, str], list[Any]],
) -> None:
    """A line longer than aiohttp's buffer ends that connection only, never the loop that replaces it."""
    with NO_RECONNECT_DELAY:
        aioclient_mock.get(f"{BASE_URL}{CONNECT_PATH}", text=live_stream("x" * 300_000))
        mock_portal()
        await _setup(hass, config_entry)

        assert len(portal_calls("GET", NEGOTIATE_PATH)) >= 2


async def _read_stream(lines: list[bytes], times: list[float]) -> list[tuple[list[str], int]]:
    """
    Run the stream reader for two devices over `lines`, the clock reading `times`; the first is the connect time.

    Returns:
        The CheckIn calls sent, as (arguments, call id).

    """
    sent: list[tuple[list[str], int]] = []

    async def request(method: str, path: str, **kwargs: Any) -> str:
        if path == SEND_PATH:
            call = json.loads(kwargs["data"]["data"])
            sent.append((call["A"], call["I"]))
        return ""

    stream = MagicMock()
    stream.content.readline = AsyncMock(side_effect=lines)
    connection = WripliLiveConnection(
        MagicMock(), BASE_URL, request=request, request_json=AsyncMock(), send=AsyncMock()
    )
    with (
        patch("custom_components.wripli.api.live._now", side_effect=times),
        pytest.raises(_ConnectionEndedError),
    ):
        # The integration's test account has one device, so only the reader itself can show two.
        await connection._async_read(stream, [MAC, OTHER_MAC], {}, lambda _: None)  # noqa: SLF001
    return sent


async def test_devices_are_checked_in_again_every_minute() -> None:
    """A device stops reporting about two minutes after a CheckIn, so every device is checked in again each minute."""
    lines = [b"data: initialized\n", f"data: {_report(MAC, 0.3, 226, -57)}\n".encode(), b"data: {}\n", b""]

    sent = await _read_stream(lines, [0, 0, 10, CHECK_IN_INTERVAL + 5])

    assert sent == [([MAC], 0), ([OTHER_MAC], 1), ([MAC], 2), ([OTHER_MAC], 3)]


async def test_connection_without_reports_ends() -> None:
    """When no device reported for REPORT_TIMEOUT in spite of the CheckIns, the connection ends for a new one."""
    lines = [b"data: initialized\n", b"data: {}\n", b"data: {}\n"]

    sent = await _read_stream(lines, [0, 0, 30, REPORT_TIMEOUT + 1])

    assert sent == [([MAC], 0), ([OTHER_MAC], 1)]


async def test_report_expires_without_waiting_for_the_next_update(
    hass: HomeAssistant,
    mock_api: AiohttpClientMocker,
    config_entry: MockConfigEntry,
    portal_calls: Callable[[str, str], list[Any]],
    freezer: FrozenDateTimeFactory,
) -> None:
    """Once no report came for LIVE_REPORT_MAX_AGE, flow and capacity turn unknown, well before the next update."""
    await _setup(hass, config_entry)
    assert hass.states.get(FLOW).state == "0.3"
    mock_api.clear_requests()
    mock_api.get(f"{BASE_URL}{NEGOTIATE_PATH}", status=500)

    freezer.tick(LIVE_REPORT_MAX_AGE + timedelta(seconds=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()

    assert hass.states.get(FLOW).state == STATE_UNKNOWN
    assert hass.states.get(CAPACITY).state == STATE_UNKNOWN
    assert portal_calls("GET", DASHBOARD_PATH) == []


async def test_failing_connection_is_logged_once_and_its_return_too(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_portal: Callable[..., None],
    config_entry: MockConfigEntry,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A connection that keeps failing warns once, not on every attempt, and says when reports arrive again."""
    with NO_RECONNECT_DELAY:
        aioclient_mock.get(f"{BASE_URL}{NEGOTIATE_PATH}", status=500)
        mock_portal()
        await _setup(hass, config_entry)

        assert caplog.text.count("The live connection keeps failing") == 1

        aioclient_mock.clear_requests()
        mock_portal()
        await _let_the_connection_run(hass)

        assert "receives reports again" in caplog.text
        assert hass.states.get(CAPACITY).state == "226.0"


@pytest.mark.parametrize(
    ("capacities", "shown"),
    [
        pytest.param([222, 0], "222.0", id="single_zero_is_a_glitch"),
        pytest.param([222, 0, 0], "222.0", id="two_zeros_are_not_enough"),
        pytest.param([222, 0, 0, 0], "0.0", id="three_zeros_are_real"),
        pytest.param([222, 0, 0, 221, 0, 0], "221.0", id="a_normal_report_starts_the_count_again"),
        pytest.param([0], STATE_UNKNOWN, id="zero_first_has_nothing_to_keep"),
    ],
)
async def test_capacity_of_zero_needs_three_reports_in_a_row(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_portal: Callable[..., None],
    config_entry: MockConfigEntry,
    live_stream: Callable[..., str],
    capacities: list[int],
    shown: str,
) -> None:
    """Devices now and then report a capacity of 0 for one report; only three in a row show as 0."""
    reports = [_report(MAC, 0.0, capacity, -57) for capacity in capacities]
    aioclient_mock.get(f"{BASE_URL}{CONNECT_PATH}", text=live_stream(*reports))
    mock_portal()
    await _setup(hass, config_entry)

    assert hass.states.get(CAPACITY).state == shown
    assert hass.states.get(FLOW).state == "0.0"


async def test_zeros_while_the_device_is_out_of_reach_never_count(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_portal: Callable[..., None],
    config_entry: MockConfigEntry,
    live_stream: Callable[..., str],
) -> None:
    """After a failed update the portal relays a placeholder 0; however many arrive, the last real capacity stays."""
    with NO_RECONNECT_DELAY:
        aioclient_mock.get(f"{BASE_URL}{CONNECT_PATH}", text=live_stream(_report(MAC, 0.0, 222, -57)))
        mock_portal()
        await _setup(hass, config_entry)

        aioclient_mock.clear_requests()
        aioclient_mock.get(f"{BASE_URL}{VACATION_STATUS_PATH}", exc=TimeoutError())
        aioclient_mock.get(f"{BASE_URL}{CONNECT_PATH}", text=live_stream("{}"))
        mock_portal()
        await _refresh(hass, config_entry)

        aioclient_mock.clear_requests()
        aioclient_mock.get(f"{BASE_URL}{VACATION_STATUS_PATH}", exc=TimeoutError())
        aioclient_mock.get(f"{BASE_URL}{CONNECT_PATH}", text=live_stream(*[_report(MAC, 0.0, 0, -51)] * 3))
        mock_portal()
        await _let_the_connection_run(hass)

        assert hass.states.get(CAPACITY).state == STATE_UNAVAILABLE

        aioclient_mock.clear_requests()
        aioclient_mock.get(f"{BASE_URL}{CONNECT_PATH}", text=live_stream("{}"))
        mock_portal()
        await _let_the_connection_run(hass)
        await _refresh(hass, config_entry)

    assert hass.states.get(CAPACITY).state == "222.0"


async def test_zeros_after_the_device_drops_between_updates_are_never_shown(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_portal: Callable[..., None],
    config_entry: MockConfigEntry,
    live_stream: Callable[..., str],
) -> None:
    """The first 0 asks for an update; when that finds the device out of reach, no 0 ever reaches the history."""
    with NO_RECONNECT_DELAY:
        aioclient_mock.get(f"{BASE_URL}{CONNECT_PATH}", text=live_stream(_report(MAC, 0.0, 222, -57)))
        mock_portal()
        await _setup(hass, config_entry)
        shown = async_capture_events(hass, EVENT_STATE_CHANGED)

        aioclient_mock.clear_requests()
        aioclient_mock.get(f"{BASE_URL}{VACATION_STATUS_PATH}", exc=TimeoutError())
        aioclient_mock.get(f"{BASE_URL}{CONNECT_PATH}", text=live_stream(*[_report(MAC, 0.0, 0, -51)] * 3))
        mock_portal()
        await _let_the_connection_run(hass)

    assert hass.states.get(CAPACITY).state == STATE_UNAVAILABLE
    assert "0.0" not in {event.data["new_state"].state for event in shown if event.data["entity_id"] == CAPACITY}


async def _refresh(hass: HomeAssistant, config_entry: MockConfigEntry) -> None:
    await hass.services.async_call(
        DOMAIN, SERVICE_REFRESH_DATA, {ATTR_CONFIG_ENTRY_ID: config_entry.entry_id}, blocking=True
    )


def test_live_report_is_read_by_mac_in_upper_case() -> None:
    """The report's MAC is matched in upper case, and the method name the way SignalR clients compare it."""
    assert parse_live_values(_report("aabbccddeeff", 0.3, 226, -57, method="updatevalveinfo")) == {
        MAC: WripliLiveValues(current_flow=0.3, capacity_remaining=226)
    }


@pytest.mark.parametrize(
    "message",
    [
        pytest.param("{}", id="keep_alive"),
        pytest.param('{"I":"0"}', id="acknowledgement"),
        pytest.param(_report(MAC, 0.3), id="too_few_arguments"),
        pytest.param(_report(MAC, True, 226, -57), id="flag_instead_of_number"),
        pytest.param(_report(MAC, 0.3, 226, -57, method="somethingElse"), id="other_call"),
        pytest.param("[]", id="not_an_object"),
    ],
)
def test_live_message_without_a_report_yields_nothing(message: str) -> None:
    """Keep-alive messages, acknowledgements and malformed reports never become values."""
    assert parse_live_values(message) == {}
