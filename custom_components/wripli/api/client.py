"""
API client for the Wripli web portal.

Wripli has no public API. The client signs in through the portal's login form, keeps the session in the cookie jar of
the session it is given, and reads the same pages and endpoints the portal's own scripts use. A request without a valid
session is answered with a redirect to the login page, which is how an expired session is recognised.
"""

import asyncio
from collections.abc import Callable
from dataclasses import replace
from datetime import date
from http import HTTPStatus
import json
import logging
import math
import socket
from typing import Any

import aiohttp
from aiohttp import hdrs

from .exceptions import (
    WripliApiClientAuthenticationError,
    WripliApiClientCommunicationError,
    WripliApiClientError,
    WripliApiClientParseError,
    WripliApiClientRateLimitError,
)
from .live import AuthFailedCallback, ReportCallback, WripliLiveConnection
from .parser import WripliDevice, is_login_page, parse_dashboard, parse_devices, parse_hourly_usage, parse_login_token

_LOGGER = logging.getLogger(__package__)

BASE_URL = "https://wripli.com"
LOGIN_PATH = "/Account/Login"
DASHBOARD_PATH = "/home/CUST"
VACATION_STATUS_PATH = "/home/GetOnVacationStatusAsync"
SET_VACATION_PATH = "/home/SetOnVacationStatusAsync"
SSID_PATH = "/Editor/_ValveSSIDPartial"
HOURLY_USAGE_PATH = "/Editor/_GeneralDataHourlyUsageTablePartial"
MANUAL_REGEN_PATH = "/Editor/ManualRegen"
SILENCE_ALARMS_PATH = "/Editor/SilenceAlarms"

REQUEST_TIMEOUT = 20
# The dashboard renders every device server-side and has taken close to 40 seconds; nothing else works without it.
DASHBOARD_TIMEOUT = 60
DEFAULT_RETRY_AFTER = 60


def _retry_after(response: aiohttp.ClientResponse) -> float:
    """
    Read the wait the API asked for.

    Returns:
        The Retry-After header in seconds, or DEFAULT_RETRY_AFTER when it is missing or not a number of seconds.

    """
    try:
        seconds = float(response.headers.get(hdrs.RETRY_AFTER, ""))
    except ValueError:
        return DEFAULT_RETRY_AFTER
    return seconds if math.isfinite(seconds) and seconds >= 0 else DEFAULT_RETRY_AFTER


def _redirects_to_login(response: aiohttp.ClientResponse) -> bool:
    return response.status in (HTTPStatus.FOUND, HTTPStatus.SEE_OTHER) and LOGIN_PATH.lower() in (
        response.headers.get(hdrs.LOCATION, "").lower()
    )


class _SessionExpiredError(Exception):
    """The portal redirected a request to its login page."""


class WripliApiClient:
    """Talk to the Wripli portal on behalf of one account."""

    def __init__(self, email: str, password: str, session: aiohttp.ClientSession) -> None:
        """
        Initialize the API client.

        Args:
            email: The account's email address.
            password: The account's password.
            session: A session with its own cookie jar; the portal keeps the login in a cookie.

        """
        self._email = email
        self._password = password
        self._session = session
        self._logged_in = False
        self._first_mac: str | None = None
        self._login_lock = asyncio.Lock()
        self._hourly_usage_missing: set[str] = set()
        self._live = WripliLiveConnection(
            session, BASE_URL, request=self._request, request_json=self._request_json, send=self._send
        )

    async def async_login(self) -> None:
        """
        Sign in through the portal's login form.

        Raises:
            WripliApiClientAuthenticationError: If the portal rejects the email or password.
            WripliApiClientCommunicationError: If the portal cannot be reached or answers unexpectedly.

        """
        status, page, _ = await self._send(hdrs.METH_GET, LOGIN_PATH)
        if status != HTTPStatus.OK:
            msg = f"The login page answered with HTTP {status}"
            raise WripliApiClientCommunicationError(msg)

        status, page, response = await self._send(
            hdrs.METH_POST,
            LOGIN_PATH,
            params={"ReturnUrl": "/"},
            data={
                "__RequestVerificationToken": parse_login_token(page),
                "IsMobile": "False",
                "Email": self._email,
                "Password": self._password,
            },
        )
        # A successful login redirects to the dashboard; a rejected one renders the form again.
        if status in (HTTPStatus.FOUND, HTTPStatus.SEE_OTHER) and not _redirects_to_login(response):
            self._logged_in = True
            return
        if status == HTTPStatus.OK and is_login_page(page):
            msg = "The portal rejected the email or password"
            raise WripliApiClientAuthenticationError(msg)
        msg = f"The login answered with HTTP {status}"
        raise WripliApiClientCommunicationError(msg)

    async def async_get_devices(self, usage_date: date) -> dict[str, WripliDevice]:
        """
        Fetch every device of the account with its current values.

        Args:
            usage_date: The day whose hourly usage gives the water used.

        Returns:
            The devices, keyed by MAC address as the portal writes it.

        """
        # Every dashboard page lists all devices, so asking for a known one saves fetching the slow page twice.
        params = {"macAddress": self._first_mac} if self._first_mac else None
        page = await self._request(hdrs.METH_GET, DASHBOARD_PATH, params=params, timeout=DASHBOARD_TIMEOUT)
        devices = parse_devices(page)
        result = {
            mac: await self.async_get_device(mac, name, usage_date, page if mac == self._first_mac else None)
            for mac, name in devices.items()
        }
        self._first_mac = next(iter(devices), None)
        return result

    async def async_listen_live(
        self, macs: Callable[[], list[str]], on_report: ReportCallback, on_auth_failed: AuthFailedCallback
    ) -> None:
        """Keep the portal's live connection open and hand every device report to `on_report`, until cancelled."""
        await self._live.async_listen(macs, on_report, on_auth_failed)

    async def async_get_device(self, mac: str, name: str, usage_date: date, page: str | None = None) -> WripliDevice:
        """
        Fetch one device's dashboard values, hourly usage, vacation mode and WiFi network.

        The water used is the sum of the hourly usage table, not the dashboard's "used today" tile: for about fifteen
        minutes after 8am the tile shows the total of an earlier day, which Home Assistant would count as real use.

        Vacation mode and the WiFi network are asked of the device through the portal: when either fails, the device is
        out of reach and the dashboard and live values are only the portal's leftovers, so the whole update fails. The
        hourly table lags behind a device in reach for hours, so a table the portal does not deliver only leaves the
        water used unknown.

        Args:
            mac: The device's MAC address as the portal writes it.
            name: The device's name.
            usage_date: The day whose hourly usage gives the water used.
            page: The device's dashboard page when it was already fetched.

        Returns:
            The device as the dashboard shows it, with the water used taken from the hourly table; the water used is
            None when the portal did not deliver that table.

        Raises:
            WripliApiClientCommunicationError: If the portal does not deliver vacation mode or the WiFi network.

        """
        params = {"macAddress": mac}
        if page is None:
            page = await self._request(hdrs.METH_GET, DASHBOARD_PATH, params=params, timeout=DASHBOARD_TIMEOUT)
        device = parse_dashboard(page, mac, name)
        on_vacation, ssid, hourly_usage = await asyncio.gather(
            self._on_vacation(params),
            self._ssid(params),
            self._hourly_usage_if_delivered(mac, params, usage_date),
        )
        water_used = sum(hourly_usage) if hourly_usage is not None else None
        if water_used is not None and device.tile_water_used_today != water_used:
            _LOGGER.debug(
                "The dashboard tile shows %s gallons used today, the hourly table for %s adds up to %s; using the table",
                device.tile_water_used_today,
                usage_date.isoformat(),
                water_used,
            )
        return replace(
            device,
            on_vacation=on_vacation,
            ssid=ssid,
            water_used_today=water_used,
            usage_date=usage_date,
            hourly_usage=hourly_usage,
        )

    async def _hourly_usage_if_delivered(
        self, mac: str, params: dict[str, str], usage_date: date
    ) -> tuple[float, ...] | None:
        """
        Read the hourly usage table, leaving the water used unknown when the portal does not deliver it.

        Warns once while the table fails, and says when it is back.

        Returns:
            One value per hour, midnight first; None when the portal did not deliver the table.

        Raises:
            WripliApiClientRateLimitError: If the portal asks for fewer requests; the whole update has to wait.

        """
        try:
            result = await self._hourly_usage(params, usage_date)
        except WripliApiClientRateLimitError:
            raise
        except WripliApiClientCommunicationError as exception:
            if mac not in self._hourly_usage_missing:
                self._hourly_usage_missing.add(mac)
                _LOGGER.warning("Water used today is unknown until the portal delivers it: %s", exception)
            return None
        if mac in self._hourly_usage_missing:
            self._hourly_usage_missing.discard(mac)
            _LOGGER.info("Water used today can be read again")
        return result

    async def _on_vacation(self, params: dict[str, str]) -> bool:
        """
        Read whether vacation mode is on.

        Returns:
            The portal's onVacation flag.

        Raises:
            WripliApiClientParseError: If the answer holds no onVacation flag.

        """
        vacation = await self._request_json(hdrs.METH_GET, VACATION_STATUS_PATH, params=params)
        if not isinstance(on_vacation := vacation.get("onVacation"), bool):
            msg = "The vacation status has no onVacation flag"
            raise WripliApiClientParseError(msg)
        return on_vacation

    async def _ssid(self, params: dict[str, str]) -> str | None:
        """
        Read the name of the WiFi network the device is connected to.

        Returns:
            The network's name, or None when the portal sends an empty one.

        """
        return (await self._request(hdrs.METH_GET, SSID_PATH, params=params)).strip() or None

    async def _hourly_usage(self, params: dict[str, str], usage_date: date) -> tuple[float, ...]:
        """
        Read the gallons used in each hour of `usage_date`.

        Returns:
            One value per hour, midnight first.

        """
        page = await self._request(
            hdrs.METH_GET,
            HOURLY_USAGE_PATH,
            params={**params, "date": f"{usage_date.month}/{usage_date.day}/{usage_date.year}"},
        )
        return parse_hourly_usage(page, usage_date)

    async def async_set_vacation(self, mac: str, *, on_vacation: bool) -> None:
        """
        Turn vacation mode on or off.

        Raises:
            WripliApiClientError: If the portal reports that the change did not succeed.

        """
        result = await self._request_json(
            hdrs.METH_POST,
            SET_VACATION_PATH,
            data={"macAddress": mac, "vacationModeOn": "true" if on_vacation else "false"},
        )
        if result.get("success") is not True:
            msg = "The portal did not accept the vacation mode change"
            raise WripliApiClientError(msg)

    async def async_regenerate_now(self, mac: str) -> None:
        """Start a regeneration immediately."""
        await self._request(hdrs.METH_POST, MANUAL_REGEN_PATH, data={"macAddress": mac})

    async def async_silence_alarms(self, mac: str) -> None:
        """Silence the device's alarms."""
        await self._request(hdrs.METH_POST, SILENCE_ALARMS_PATH, data={"macAddress": mac})

    async def _request_json(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        """
        Perform an authenticated request whose answer is a JSON object.

        Returns:
            The decoded object.

        Raises:
            WripliApiClientCommunicationError: If the answer is not a JSON object.

        """
        text = await self._request(method, path, **kwargs)
        try:
            result = json.loads(text)
        except ValueError as exception:
            msg = f"{path} did not answer with JSON"
            raise WripliApiClientCommunicationError(msg) from exception
        if not isinstance(result, dict):
            msg = f"{path} did not answer with a JSON object"
            raise WripliApiClientCommunicationError(msg)
        return result

    async def _request(self, method: str, path: str, **kwargs: Any) -> str:
        """
        Perform a request that needs a session, signing in first or again when the portal asks for it.

        Returns:
            The response body.

        Raises:
            WripliApiClientAuthenticationError: If the portal still sends us to the login page after signing in.

        """
        for _ in range(2):
            if not self._logged_in:
                async with self._login_lock:
                    if not self._logged_in:
                        await self.async_login()
            try:
                return await self._authenticated(method, path, **kwargs)
            except _SessionExpiredError:
                self._logged_in = False
        msg = "The portal keeps asking to sign in"
        raise WripliApiClientAuthenticationError(msg)

    async def _authenticated(self, method: str, path: str, **kwargs: Any) -> str:
        """
        Perform one request inside the current session.

        Returns:
            The response body.

        Raises:
            _SessionExpiredError: If the portal redirected to its login page.
            WripliApiClientCommunicationError: For any other status than 200.

        """
        status, text, response = await self._send(method, path, **kwargs)
        if _redirects_to_login(response):
            raise _SessionExpiredError
        if status != HTTPStatus.OK:
            msg = f"{path} answered with HTTP {status}"
            raise WripliApiClientCommunicationError(msg)
        return text

    async def _send(
        self, method: str, path: str, *, timeout: float = REQUEST_TIMEOUT, **kwargs: Any
    ) -> tuple[int, str, aiohttp.ClientResponse]:
        """
        Perform a request without following redirects and translate transport errors into client exceptions.

        Returns:
            The status, the body and the response.

        Raises:
            WripliApiClientRateLimitError: If the portal asks for fewer requests.
            WripliApiClientCommunicationError: If the request does not complete.

        """
        try:
            async with (
                asyncio.timeout(timeout),
                self._session.request(method, f"{BASE_URL}{path}", allow_redirects=False, **kwargs) as response,
            ):
                if response.status == HTTPStatus.TOO_MANY_REQUESTS:
                    msg = "Rate limited by the portal"
                    raise WripliApiClientRateLimitError(msg, retry_after=_retry_after(response))
                return response.status, await response.text(), response
        except TimeoutError as exception:
            msg = f"Timeout talking to the portal - {exception}"
            raise WripliApiClientCommunicationError(msg) from exception
        except (aiohttp.ClientError, socket.gaierror) as exception:
            msg = f"Error talking to the portal - {exception}"
            raise WripliApiClientCommunicationError(msg) from exception
