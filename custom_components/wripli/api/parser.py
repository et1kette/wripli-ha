"""
Read device data out of the Wripli portal's server-rendered pages.

The portal has no data API for these values; they exist only in the HTML of the dashboard. Each value is located by the
element id the portal's own scripts use, so a layout change that keeps the ids keeps working.
"""

from dataclasses import dataclass
from datetime import date
import html
import json
import re

from .exceptions import WripliApiClientParseError

_TOKEN = re.compile(r'name="__RequestVerificationToken"[^>]*\bvalue="([^"]+)"')
_LOGIN_FORM = re.compile(r'id="loginForm"')
_NAMES = re.compile(r"var names = (\[.*?\]);")
_MACS = re.compile(r"var macids = (\[.*?\]);")
_ERRORS = re.compile(r'id="statusButtonText".*?(\d+)\s+Errors?', re.DOTALL)
_DAYS_TO_REGEN = re.compile(r"Days remaining to Regen:\s*<span[^>]*>\s*(\d+)\s*</span>")
_MODEL = re.compile(r'<p class="font-weight-bold">([^<]+)</p>\s*(?:<p>\s*</p>\s*)*</aside>')
_STAT = r'id="{}".*?class="stat-number[^"]*">\s*([-\d.,]+)\s*<'
_HOURLY_DAY = re.compile(r'id="HourlyGeneralData(\d{8})"')
_HOURLY_GALLONS_ROW = re.compile(r"<th>\s*GALS\s*</th>(.*?)</tr>", re.DOTALL)
_CELL = re.compile(r"<td[^>]*>(.*?)</td>", re.DOTALL)
HOURS_PER_DAY = 24

# Element id of each dashboard tile, by the field it fills.
_STAT_IDS = {
    "current_flow": "currentFlowRate",
    "tile_water_used_today": "todaysWaterUsage",
    "peak_flow_7d": "pastWeekPeakFlowRate",
    "capacity_remaining": "capacityRemaining",
}


@dataclass(frozen=True, kw_only=True)
class WripliDevice:
    """One water treatment system as the portal's dashboard shows it."""

    mac: str
    name: str
    model: str | None
    error_count: int | None
    days_to_regeneration: int | None
    current_flow: float | None
    peak_flow_7d: float | None
    capacity_remaining: float | None
    # Only compared with the hourly table: for about fifteen minutes after 8am the tile shows an earlier day's total.
    tile_water_used_today: float | None
    on_vacation: bool | None = None
    ssid: str | None = None
    usage_date: date | None = None
    hourly_usage: tuple[float, ...] | None = None
    water_used_today: float | None = None


def parse_login_token(page: str) -> str:
    """
    Return the anti-forgery token the login form posts back.

    Raises:
        WripliApiClientParseError: If the page has no login token.

    """
    if match := _TOKEN.search(page):
        return match.group(1)
    msg = "The login page has no verification token"
    raise WripliApiClientParseError(msg)


def is_login_page(page: str) -> bool:
    """Return True when the portal answered with its login form instead of the page asked for."""
    return bool(_LOGIN_FORM.search(page))


def parse_devices(page: str) -> dict[str, str]:
    """
    Return the account's devices as MAC address to name, from any dashboard page.

    Raises:
        WripliApiClientParseError: If the page does not list the devices.

    """
    names, macs = _NAMES.search(page), _MACS.search(page)
    if names is None or macs is None:
        msg = "The dashboard does not list the account's devices"
        raise WripliApiClientParseError(msg)
    try:
        return dict(zip(json.loads(macs.group(1)), json.loads(names.group(1)), strict=True))
    except ValueError as exception:
        msg = "The dashboard's device list is malformed"
        raise WripliApiClientParseError(msg) from exception


def parse_dashboard(page: str, mac: str, name: str) -> WripliDevice:
    """
    Read one device's values from its dashboard page.

    A single missing tile is reported as None; a page with none of them is not a dashboard.

    Raises:
        WripliApiClientParseError: If the page carries none of the dashboard values.

    """
    stats = {
        field: _number(re.search(_STAT.format(element_id), page, re.DOTALL)) for field, element_id in _STAT_IDS.items()
    }
    if all(value is None for value in stats.values()):
        msg = "The dashboard page carries none of the expected values"
        raise WripliApiClientParseError(msg)

    model = _MODEL.search(page)
    return WripliDevice(
        mac=mac,
        name=name,
        model=html.unescape(model.group(1)).strip() if model else None,
        error_count=_integer(_ERRORS.search(page)),
        days_to_regeneration=_integer(_DAYS_TO_REGEN.search(page)),
        current_flow=stats["current_flow"],
        peak_flow_7d=stats["peak_flow_7d"],
        capacity_remaining=stats["capacity_remaining"],
        tile_water_used_today=stats["tile_water_used_today"],
    )


def parse_hourly_usage(page: str, day: date) -> tuple[float, ...]:
    """
    Read the gallons used in each hour of one day, midnight first, from the hourly usage table.

    Hours that have not been reported yet read 0, the same as an hour without use.

    Raises:
        WripliApiClientParseError: If the table is for another day or does not hold one value for each hour.

    """
    shown = _HOURLY_DAY.search(page)
    if shown is None or shown.group(1) != f"{day:%Y%m%d}":
        msg = f"The hourly usage table is not the one for {day.isoformat()}"
        raise WripliApiClientParseError(msg)

    cells = [cell for row in _HOURLY_GALLONS_ROW.findall(page) for cell in _CELL.findall(row)]
    try:
        hours = tuple(_to_float(cell) for cell in cells)
    except ValueError as exception:
        msg = "The hourly usage table holds a value that is not a number"
        raise WripliApiClientParseError(msg) from exception
    if len(hours) != HOURS_PER_DAY:
        msg = f"The hourly usage table holds {len(hours)} values instead of one for each hour"
        raise WripliApiClientParseError(msg)
    return hours


def _number(match: re.Match[str] | None) -> float | None:
    if match is None:
        return None
    try:
        return _to_float(match.group(1))
    except ValueError:
        return None


def _to_float(text: str) -> float:
    """
    Read a number as the portal writes it, with thousands separators.

    Raises:
        ValueError: If the text is not a number.

    """
    return float(text.strip().replace(",", ""))


def _integer(match: re.Match[str] | None) -> int | None:
    return int(match.group(1)) if match else None
