"""
Water used today as far as the device's own meter backs it up.

The hourly usage table sometimes claims water nobody used: on 2 December it summed to 238 gallons for over an hour
while the house had used about 40, then fell back to 59. A `total_increasing` sensor counts such a jump and the fall
after it as real use. Capacity remaining falls by exactly the water the house uses, so the sum of its falls since
midnight — "metered today" — is the most the table can honestly claim. A table above it, or below the value already
shown, keeps the value already shown.
"""

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING, Any

from custom_components.wripli.const import DOMAIN, LOGGER
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

STORAGE_VERSION = 1
SAVE_DELAY = 10
# Capacity is reported in whole gallons, and a regeneration while the device goes unseen hides the use before it.
MARGIN_GALLONS = 10.0
MARGIN_SHARE = 0.1


def water_usage_store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    """
    Return the store that keeps the meters of one config entry across restarts.

    Returns:
        The store.

    """
    return Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}.water_usage")


@dataclass(slots=True)
class _Meter:
    """One device's metered use per day, and the water used today Home Assistant last showed."""

    capacity: float | None = None
    seen: datetime | None = None
    # None for a day whose metered use misses water: the meter started that day, capacity sat at 0 and could fall no
    # further, or a regeneration happened unseen.
    metered: dict[date, float | None] = field(default_factory=dict)
    shown: tuple[date, float] | None = None


class WripliWaterUsageCheck:
    """
    Meter each device's use from its capacity reports, and hold back a table total the meter does not back up.

    A held-back total keeps the value shown rather than being clamped to the metered use: a clamp would count the margin
    of a bogus total as real use for good, on a sensor that only ever adds.
    """

    def __init__(self, store: Store[dict[str, Any]], max_gap: timedelta) -> None:
        """Keep the meters in `store`; reports further apart than `max_gap` mean the device went unseen in between."""
        self._store = store
        self._max_gap = max_gap
        # Keyed by MAC address in upper case.
        self._meters: dict[str, _Meter] = {}

    async def async_load(self) -> None:
        """Read the meters saved before the last restart."""
        for mac, saved in (await self._store.async_load() or {}).items():
            self._meters[mac] = _Meter(
                capacity=saved["capacity"],
                seen=dt_util.parse_datetime(saved["seen"]) if saved["seen"] else None,
                metered={date.fromisoformat(day): used for day, used in saved["metered"].items()},
                shown=(date.fromisoformat(saved["shown"][0]), saved["shown"][1]) if saved["shown"] else None,
            )

    def async_schedule_save(self) -> None:
        """
        Save the meters shortly.

        Called once per update, never per live report: every call restarts the delay, and reports come every few
        seconds, so the save would never happen.
        """
        self._store.async_delay_save(self._saved, SAVE_DELAY)

    def capacity_reported(self, mac: str, capacity: float, now: datetime) -> None:
        """
        Add the fall since the device's previous report to the day's metered use.

        A fall across midnight while the device went unseen counts for both days, since it cannot be split: the table
        is yesterday's until the usage day changes, and must not be held back for use the meter put on today.
        """
        meter = self._meter(mac)
        day = dt_util.as_local(now).date()
        if day not in meter.metered:
            yesterday = day - timedelta(days=1)
            meter.metered = {kept: used for kept, used in meter.metered.items() if kept >= yesterday}
            meter.metered[day] = 0.0
        days = {day}
        if meter.seen is not None and (previous := dt_util.as_local(meter.seen).date()) in meter.metered:
            days.add(previous)
        for counted in days:
            used = meter.metered[counted]
            if (
                meter.capacity is None
                or capacity <= 0
                or (capacity > meter.capacity and meter.seen is not None and now - meter.seen > self._max_gap)
            ):
                meter.metered[counted] = None
            elif used is not None and capacity < meter.capacity:
                meter.metered[counted] = used + meter.capacity - capacity
        meter.capacity, meter.seen = capacity, now

    async def async_save(self) -> None:
        """Save the meters now, so a reload of the entry reads what this instance last knew."""
        await self._store.async_save(self._saved())

    def believed(self, mac: str, usage_date: date | None, water_used: float | None, *, live: bool) -> float | None:
        """
        Return the water used today Home Assistant should show for the table's `water_used`.

        `live` says whether the device reported recently; without that, the metered use may miss water the table
        already holds, so only a fall is held back.

        Returns:
            `water_used`, or the value shown before when the table fell or claims more than was metered; None when
            nothing was shown yet that day.

        """
        if water_used is None or usage_date is None:
            return water_used
        meter = self._meter(mac)
        shown = meter.shown[1] if meter.shown and meter.shown[0] == usage_date else None
        if shown is not None and water_used < shown:
            LOGGER.debug("The hourly usage table fell from %s to %s gallons; keeping %s", shown, water_used, shown)
            return shown
        metered = meter.metered.get(usage_date)
        if live and metered is not None and water_used > metered + max(MARGIN_GALLONS, MARGIN_SHARE * metered):
            LOGGER.debug(
                "The hourly usage table claims %s gallons, the device metered %s; keeping %s",
                water_used,
                metered,
                shown,
            )
            return shown
        meter.shown = (usage_date, water_used)
        return water_used

    def _meter(self, mac: str) -> _Meter:
        if (meter := self._meters.get(mac)) is None:
            meter = self._meters[mac] = _Meter()
        return meter

    def _saved(self) -> dict[str, Any]:
        return {
            mac: {
                "capacity": meter.capacity,
                "seen": meter.seen.isoformat() if meter.seen else None,
                "metered": {day.isoformat(): used for day, used in meter.metered.items()},
                "shown": [meter.shown[0].isoformat(), meter.shown[1]] if meter.shown else None,
            }
            for mac, meter in self._meters.items()
        }
