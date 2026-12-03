"""Data update coordinator for wripli."""

import asyncio
import contextlib
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from custom_components.wripli.api import (
    WripliApiClientAuthenticationError,
    WripliApiClientError,
    WripliApiClientRateLimitError,
    WripliDevice,
    WripliLiveValues,
)
from custom_components.wripli.const import DOMAIN, LOGGER
from homeassistant.core import CALLBACK_TYPE, callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .water_usage import WripliWaterUsageCheck, water_usage_store

if TYPE_CHECKING:
    from custom_components.wripli.data import WripliConfigEntry
    from homeassistant.core import HomeAssistant

MIN_RETRY_AFTER = 10.0
# The portal refreshes today's usage hourly; flow and capacity are the values that move faster.
UPDATE_INTERVAL = timedelta(minutes=5)
# The portal publishes each hour 15-20 minutes after it ends. Reading yesterday's table until then keeps its last hour,
# which would otherwise never reach Home Assistant.
USAGE_DAY_GRACE = timedelta(minutes=45)
# Devices report every few seconds while they are checked in; an older report is no longer current flow.
LIVE_REPORT_MAX_AGE = timedelta(seconds=60)
# A single report of 0 capacity between normal values is a glitch; this many in a row is a real 0.
ZERO_CAPACITY_REPORTS = 3
# The first report usually arrives two or three seconds after the connection opens.
FIRST_LIVE_REPORT_TIMEOUT = 10


@dataclass(frozen=True, slots=True)
class _LiveReading:
    """A device's latest live report as Home Assistant believes it, and when it arrived."""

    current_flow: float
    capacity_remaining: float | None
    received: datetime


class WripliDataUpdateCoordinator(DataUpdateCoordinator[dict[str, WripliDevice]]):
    """Fetch every device of the account once per interval and hand them to the entities, keyed by MAC address."""

    config_entry: WripliConfigEntry

    def __init__(self, hass: HomeAssistant, config_entry: WripliConfigEntry) -> None:
        """Set up the coordinator for one config entry."""
        super().__init__(
            hass,
            LOGGER,
            name=DOMAIN,
            config_entry=config_entry,
            update_interval=UPDATE_INTERVAL,
            always_update=False,
        )
        # Latest reading over the live connection, keyed by MAC address in upper case.
        self._live_readings: dict[str, _LiveReading] = {}
        # When the current run of capacity-0 reports began and how many it holds, by MAC address in upper case.
        self._zero_runs: dict[str, tuple[datetime, int]] = {}
        # When the last update that reached the devices started.
        self._reached_at: datetime | None = None
        self._first_live_report = asyncio.Event()
        self._cancel_live_expiry: CALLBACK_TYPE | None = None
        self._water_usage = WripliWaterUsageCheck(water_usage_store(hass, config_entry.entry_id), LIVE_REPORT_MAX_AGE)

    async def _async_setup(self) -> None:
        """Read the water usage meters saved before the last restart, and save them again on unload."""
        await self._water_usage.async_load()
        self.config_entry.async_on_unload(self._water_usage.async_save)

    async def async_start_live_connection(self) -> None:
        """
        Keep the portal's live connection open while the entry is loaded, and wait briefly for the first report.

        Waiting up to FIRST_LIVE_REPORT_TIMEOUT lets the entities start with live flow and capacity; without it, both
        would start unknown and show their first value seconds later on every restart.
        """
        self.config_entry.async_create_background_task(
            self.hass,
            self.config_entry.runtime_data.client.async_listen_live(
                lambda: list(self.data or {}), self._async_live_report, self._async_live_auth_failed
            ),
            name=f"{DOMAIN} live connection {self.config_entry.entry_id}",
        )
        self.config_entry.async_on_unload(self._async_cancel_live_expiry)
        with contextlib.suppress(TimeoutError):
            async with asyncio.timeout(FIRST_LIVE_REPORT_TIMEOUT):
                await self._first_live_report.wait()

    @callback
    def _async_live_report(self, reports: dict[str, WripliLiveValues]) -> None:
        """
        Show what the devices just reported.

        Entities are told directly: async_set_updated_data would restart the update interval on every report, and the
        devices report every few seconds, so the regular update would never run.
        """
        now = dt_util.utcnow()
        for mac, values in reports.items():
            previous = self._live_readings.get(mac)
            if previous is not None and previous.received < now - LIVE_REPORT_MAX_AGE:
                previous = None
            capacity = self._believed_capacity(mac, values.capacity_remaining, previous, now)
            self._live_readings[mac] = _LiveReading(values.current_flow, capacity, now)
            if capacity is not None:
                self._water_usage.capacity_reported(mac, capacity, now)
        self._async_cancel_live_expiry()
        self._cancel_live_expiry = async_call_later(self.hass, LIVE_REPORT_MAX_AGE, self._async_live_expired)
        if self.data:
            self._first_live_report.set()
            self._async_show_live_values(now)

    @callback
    def _async_live_auth_failed(self) -> None:
        """
        Ask for the password again; its success reloads the entry, which opens a new live connection.

        The live connection stopped rather than post a rejected password again, and the regular update may not hit the
        same rejection, so reauthentication has to start here or the live values would stay unknown until a reload.
        """
        self.config_entry.async_start_reauth(self.hass)

    @callback
    def _async_live_expired(self, now: datetime) -> None:
        """Clear flow and capacity once no device reported for LIVE_REPORT_MAX_AGE, rather than at the next update."""
        self._cancel_live_expiry = None
        if self.data:
            self._async_show_live_values(now)

    @callback
    def _async_cancel_live_expiry(self) -> None:
        if self._cancel_live_expiry is not None:
            self._cancel_live_expiry()
            self._cancel_live_expiry = None

    @callback
    def _async_show_live_values(self, now: datetime) -> None:
        if self.data and (updated := self._with_live_values(self.data, now)) is not self.data:
            self.data = updated
            self.async_update_listeners()

    def _believed_capacity(
        self, mac: str, capacity: float, previous: _LiveReading | None, now: datetime
    ) -> float | None:
        """
        Hold a reported capacity of 0 back until ZERO_CAPACITY_REPORTS reports in a row say so, with the device in reach.

        Devices now and then report 0 for a single report between normal values, and while the portal cannot reach a
        device it relays a placeholder 0 every few seconds. A real 0 — a regeneration is due — lasts, and the device
        still answers the portal. So no 0 counts while the last update failed, the first 0 of a run asks for an update,
        and the run is believed only once an update that started after it reached the devices; a failed update ends
        the run. Until then the device's last believed capacity stays.

        Returns:
            The capacity Home Assistant should show; None when a 0 is not believed yet and no recent reading came
            before it.

        """
        if capacity != 0 or previous is None or not self.last_update_success:
            self._zero_runs.pop(mac, None)
        if capacity != 0:
            return capacity
        if not self.last_update_success:
            return previous.capacity_remaining if previous else None
        since, zeros = self._zero_runs.get(mac, (now, 0))
        if zeros == 0:
            self.config_entry.async_create_background_task(
                self.hass, self.async_request_refresh(), name=f"{DOMAIN} check a capacity of 0 {mac}"
            )
        self._zero_runs[mac] = (since, zeros + 1)
        if self._zero_run_believed(mac):
            return capacity
        return previous.capacity_remaining if previous else None

    def _zero_run_believed(self, mac: str) -> bool:
        if (run := self._zero_runs.get(mac)) is None:
            return False
        since, zeros = run
        return zeros >= ZERO_CAPACITY_REPORTS and self._reached_at is not None and self._reached_at >= since

    def _with_live_values(self, devices: dict[str, WripliDevice], now: datetime) -> dict[str, WripliDevice]:
        """
        Take current flow and capacity from each device's latest reading, or leave them unknown without a recent one.

        The dashboard page's own values are never used: they come from a report that can be hours old, 702 gallons of
        capacity where the device reported 224, and every restart would record them as a spike.

        Returns:
            `devices` itself when nothing changed, otherwise a copy with the changed devices replaced.

        """
        oldest = now - LIVE_REPORT_MAX_AGE
        result = devices
        for mac, device in devices.items():
            reading = self._live_readings.get(mac.upper())
            fresh = reading is not None and reading.received >= oldest
            flow = reading.current_flow if reading and fresh else None
            capacity = reading.capacity_remaining if reading and fresh else None
            if (device.current_flow, device.capacity_remaining) != (flow, capacity):
                if result is devices:
                    result = dict(devices)
                result[mac] = replace(device, current_flow=flow, capacity_remaining=capacity)
        return result

    async def _async_update_data(self) -> dict[str, WripliDevice]:
        """
        Fetch the current state of every device, with the latest live report for current flow and capacity.

        Water used today is the hourly usage table's sum only as far as the device's own capacity reports back it up;
        see `WripliWaterUsageCheck`.

        Returns:
            The devices, keyed by MAC address.

        Raises:
            ConfigEntryAuthFailed: If the portal rejected the credentials; triggers reauth.
            UpdateFailed: If the fetch failed for any other reason; after a rate limit, it carries the wait the portal
                asked for.

        """
        started = dt_util.utcnow()
        usage_date = (dt_util.now() - USAGE_DAY_GRACE).date()
        try:
            try:
                devices = await self.config_entry.runtime_data.client.async_get_devices(usage_date)
            except WripliApiClientError:
                self._zero_runs.clear()
                raise
        except WripliApiClientAuthenticationError as exception:
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN,
                translation_key="authentication_failed",
            ) from exception
        except WripliApiClientRateLimitError as exception:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="update_failed",
                retry_after=self._bounded_retry_after(exception.retry_after),
            ) from exception
        except WripliApiClientError as exception:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="update_failed",
            ) from exception
        self._reached_at = started
        for mac, reading in self._live_readings.items():
            if self._zero_run_believed(mac):
                self._live_readings[mac] = replace(reading, capacity_remaining=0.0)
        devices = self._with_live_values(devices, dt_util.utcnow())
        for mac, device in devices.items():
            believed = self._water_usage.believed(
                mac.upper(), device.usage_date, device.water_used_today, live=device.capacity_remaining is not None
            )
            if believed != device.water_used_today:
                devices[mac] = replace(device, water_used_today=believed)
        self._water_usage.async_schedule_save()
        return devices

    def _bounded_retry_after(self, seconds: float) -> float:
        """
        Keep the wait a rate limit asks for between MIN_RETRY_AFTER and the regular update interval.

        Returns:
            The seconds until the next poll.

        """
        if self.update_interval:
            seconds = min(seconds, self.update_interval.total_seconds())
        return max(seconds, MIN_RETRY_AFTER)
