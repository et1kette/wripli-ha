"""Tests for holding water used today back when the device's own meter does not back the hourly usage table up."""

import asyncio
from collections.abc import Awaitable, Callable, Coroutine
from datetime import datetime, timedelta
import json
from typing import Any

from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker, AiohttpClientMockResponse

from custom_components.wripli.api.client import BASE_URL, HOURLY_USAGE_PATH
from custom_components.wripli.api.live import CONNECT_PATH
from custom_components.wripli.const import DOMAIN
from custom_components.wripli.coordinator.water_usage import SAVE_DELAY, STORAGE_VERSION, water_usage_store
from custom_components.wripli.service_actions import SERVICE_REFRESH_DATA
from homeassistant.const import ATTR_CONFIG_ENTRY_ID
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

pytestmark = pytest.mark.usefixtures("live_connection", "at_now")

MAC = "AABBCCDDEEFF"
WATER_USED = "sensor.test_house_water_used_today"
# The table total the first update shows; setup runs it before the live connection opens, so it is never checked.
FIRST_TOTAL = 30
# 2 December, a minute after the burst began; the device reports 900 gallons, 4 below the meter's last report.
NOW = datetime(2026, 12, 2, 8, 0)
REPORTED_CAPACITY = 900
METERED = 34

type ShownAfter = Callable[..., Awaitable[list[str]]]


@pytest.fixture
def at_now(freezer: FrozenDateTimeFactory) -> None:
    """Freeze the clock at NOW, in Home Assistant's time zone."""
    freezer.move_to(NOW.replace(tzinfo=dt_util.get_default_time_zone()))


def _meter(**changes: Any) -> dict[str, Any]:
    """Return a saved meter that has followed the device all day, with `changes` applied; `seen` is a time before NOW."""
    return {
        "capacity": 904,
        "seen": timedelta(seconds=30),
        "metered": {"2026-12-02": METERED - 4},
        "shown": ["2026-12-02", 25],
    } | changes


def _total_answer(
    hourly_usage_page: Callable[..., str], totals: list[float]
) -> Callable[..., Coroutine[Any, Any, AiohttpClientMockResponse]]:
    """
    Return a mock answer that sends the asked-for day's table, adding up to the next of `totals` on each request.

    Once they run out it keeps sending the last, so an update the integration starts on its own does not break the mock.

    Returns:
        The answer.

    """
    remaining = iter(totals)

    async def answer(method: str, url: Any, data: object) -> AiohttpClientMockResponse:
        day = datetime.strptime(url.query["date"], "%m/%d/%Y").date()
        return AiohttpClientMockResponse(
            method, url, text=hourly_usage_page(day, [next(remaining, totals[-1]), *[0] * 23])
        )

    return answer


@pytest.fixture
def shown_after(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_portal: Callable[..., None],
    config_entry: MockConfigEntry,
    hass_storage: dict[str, Any],
    hourly_usage_page: Callable[..., str],
    live_stream: Callable[..., str],
) -> ShownAfter:
    """
    Return a function that sets the integration up with a meter saved, then updates once per table total after the first.

    Returns:
        The function: `(meter, totals, capacities=(REPORTED_CAPACITY,))` to the water used shown after setup and after
        each update; `capacities` are the live reports, in order.

    """

    async def run(
        meter: dict[str, Any] | None, totals: list[float], capacities: tuple[int, ...] = (REPORTED_CAPACITY,)
    ) -> list[str]:
        config_entry.add_to_hass(hass)
        if meter is not None:
            key = water_usage_store(hass, config_entry.entry_id).key
            saved = meter | {"seen": (dt_util.utcnow() - meter["seen"]).isoformat()}
            hass_storage[key] = {"version": STORAGE_VERSION, "key": key, "data": {MAC: saved}}
        reports = [
            json.dumps({"C": "d-1,0|A,0", "M": [{"H": "valveupdate", "M": "updateValveInfo", "A": [MAC, 0, c, -57]}]})
            for c in capacities
        ]
        aioclient_mock.get(f"{BASE_URL}{CONNECT_PATH}", text=live_stream(*reports))
        aioclient_mock.get(f"{BASE_URL}{HOURLY_USAGE_PATH}", side_effect=_total_answer(hourly_usage_page, totals))
        mock_portal()
        await hass.config_entries.async_setup(config_entry.entry_id)
        for _ in range(20):
            await asyncio.sleep(0)
        await hass.async_block_till_done()

        shown = [hass.states.get(WATER_USED).state]
        for _ in totals[1:]:
            await hass.services.async_call(
                DOMAIN, SERVICE_REFRESH_DATA, {ATTR_CONFIG_ENTRY_ID: config_entry.entry_id}, blocking=True
            )
            shown.append(hass.states.get(WATER_USED).state)
        return shown

    return run


@pytest.mark.parametrize(
    ("meter", "totals", "shown"),
    [
        pytest.param(_meter(), [30, 238, 34], ["30.0", "30.0", "34.0"], id="burst_above_metered_is_held"),
        pytest.param(_meter(), [30, 44, 45], ["30.0", "44.0", "44.0"], id="ten_gallons_of_margin"),
        pytest.param(
            _meter(metered={"2026-12-02": 196}), [30, 220, 221], ["30.0", "220.0", "220.0"], id="ten_percent_of_margin"
        ),
        pytest.param(_meter(), [30, 20, 31], ["30.0", "30.0", "31.0"], id="fall_is_held"),
        pytest.param(
            _meter(shown=["2026-12-01", 218]), [5, 3], ["5.0", "5.0"], id="new_day_starts_low_and_never_falls"
        ),
        pytest.param(_meter(metered={"2026-12-02": None}), [30, 238], ["30.0", "238.0"], id="day_not_fully_metered"),
        pytest.param(None, [30, 238, 20], ["30.0", "238.0", "238.0"], id="meter_starts_today"),
        pytest.param(
            _meter(capacity=91, seen=timedelta(hours=4, minutes=10)),
            [30, 238],
            ["30.0", "238.0"],
            id="regeneration_while_unseen",
        ),
        pytest.param(
            _meter(capacity=91, seen=timedelta(seconds=30)), [30, 238], ["30.0", "30.0"], id="regeneration_seen_live"
        ),
        pytest.param(
            _meter(capacity=930, seen=timedelta(hours=2, minutes=18), metered={"2026-12-02": 4}),
            [30, 238, 34],
            ["30.0", "30.0", "34.0"],
            id="use_while_unseen_counts",
        ),
    ],
)
async def test_water_used_follows_the_device_meter(
    shown_after: ShownAfter, meter: dict[str, Any] | None, totals: list[float], shown: list[str]
) -> None:
    """A table above what capacity metered today, or below the value shown, keeps the value shown."""
    assert await shown_after(meter, totals) == shown


async def test_meter_survives_a_restart(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    hass_storage: dict[str, Any],
    freezer: FrozenDateTimeFactory,
    shown_after: ShownAfter,
) -> None:
    """The meter is saved, so the use before a restart still backs up the table after it."""
    await shown_after(_meter(), [FIRST_TOTAL])
    seen = dt_util.utcnow().isoformat()

    freezer.tick(timedelta(seconds=SAVE_DELAY))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()

    assert hass_storage[water_usage_store(hass, config_entry.entry_id).key]["data"][MAC] == {
        "capacity": REPORTED_CAPACITY,
        "seen": seen,
        "metered": {"2026-12-02": METERED},
        "shown": ["2026-12-02", FIRST_TOTAL],
    }


async def test_removed_entry_deletes_its_meter(
    hass: HomeAssistant, config_entry: MockConfigEntry, hass_storage: dict[str, Any], shown_after: ShownAfter
) -> None:
    """Removing the entry leaves no meter behind in Home Assistant's storage."""
    await shown_after(_meter(), [FIRST_TOTAL])

    await hass.config_entries.async_remove(config_entry.entry_id)
    await hass.async_block_till_done()

    assert water_usage_store(hass, config_entry.entry_id).key not in hass_storage


async def test_use_across_midnight_while_unseen_still_backs_up_yesterday(
    freezer: FrozenDateTimeFactory, shown_after: ShownAfter
) -> None:
    """Until 00:45 the table is yesterday's, so use metered across midnight counts for yesterday too."""
    freezer.move_to(datetime(2026, 12, 2, 0, 20, tzinfo=dt_util.get_default_time_zone()))
    meter = _meter(
        capacity=REPORTED_CAPACITY + 25,
        seen=timedelta(minutes=50),
        metered={"2026-12-01": 100},
        shown=["2026-12-01", 100],
    )

    assert await shown_after(meter, [100, 125]) == ["100.0", "125.0"]


async def test_capacity_at_zero_leaves_the_day_unchecked(shown_after: ShownAfter) -> None:
    """At 0 capacity cannot fall any further while water is still used, so the meter no longer backs anything up."""
    meter = _meter(capacity=5)

    shown = await shown_after(meter, [30, 238], capacities=(0, 0, 0))

    assert shown[-1] == "238.0"
