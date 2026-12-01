"""
Receive devices' current values from the portal's live connection.

The portal's dashboard renders current flow and capacity remaining from the device's last report, which can be hours
old. Its page then opens an ASP.NET SignalR 2 hub with the server-sent events transport and asks each device to check
in, after which the device reports every few seconds on its own, between the hub's keep-alive messages. This module speaks
just enough of that protocol to keep such a connection open, and opens a new one whenever it drops or goes quiet.
"""

import asyncio
from collections.abc import Awaitable, Callable, Iterator
from http import HTTPStatus
import itertools
import json
import logging
import time
from typing import Any

import aiohttp
from aiohttp import hdrs
from aiohttp.http_exceptions import HttpProcessingError

from .exceptions import WripliApiClientAuthenticationError, WripliApiClientError, WripliApiClientRateLimitError
from .parser import WripliLiveValues, parse_live_values

_LOGGER = logging.getLogger(__package__)

NEGOTIATE_PATH = "/signalr/negotiate"
CONNECT_PATH = "/signalr/connect"
START_PATH = "/signalr/start"
SEND_PATH = "/signalr/send"
ABORT_PATH = "/signalr/abort"
PROTOCOL = "1.5"
HUB = "valveupdate"
CHECK_IN = "CheckIn"
CONNECTION_DATA = json.dumps([{"name": HUB}], separators=(",", ":"))

# The hub sends a keep-alive well within its 20 second KeepAliveTimeout; silence beyond this means the stream is dead.
SILENCE_TIMEOUT = 40
# Devices report every few seconds once checked in; one silent this long is checked in again, and when every device
# is silent this long, a new connection is opened.
REPORT_TIMEOUT = 120
RECONNECT_DELAY_MIN = 5
RECONNECT_DELAY_MAX = 300
# Closing runs while the entry unloads, which waits only 10 seconds for background tasks.
ABORT_TIMEOUT = 5
# One dropped connection is routine; this many in a row without a report is worth a warning.
FAILURES_BEFORE_WARNING = 3

# The reader's clock, apart so a test can move it.
_now = time.monotonic

type _Request = Callable[..., Awaitable[str]]
type _RequestJson = Callable[..., Awaitable[dict[str, Any]]]
type _Send = Callable[..., Awaitable[tuple[int, str, aiohttp.ClientResponse]]]
type ReportCallback = Callable[[dict[str, WripliLiveValues]], None]
type AuthFailedCallback = Callable[[], None]


class _ConnectionEndedError(Exception):
    """The live connection ended or went quiet; a new one is opened after a delay."""


class WripliLiveConnection:
    """One account's live connection, through the client's signed-in session and request helpers."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        base_url: str,
        *,
        request: _Request,
        request_json: _RequestJson,
        send: _Send,
    ) -> None:
        """Use the client's session, so the live connection shares its sign-in."""
        self._session = session
        self._base_url = base_url
        self._request = request
        self._request_json = request_json
        self._send = send

    async def async_listen(
        self, macs: Callable[[], list[str]], on_report: ReportCallback, on_auth_failed: AuthFailedCallback
    ) -> None:
        """
        Keep a live connection open and hand every report to `on_report`, until cancelled or the sign-in is rejected.

        Each connection checks in the devices `macs` returns at that moment. A connection that fails, ends or goes
        quiet is replaced after a delay that doubles up to RECONNECT_DELAY_MAX and starts over once a report arrives.
        A rejected sign-in calls `on_auth_failed` and stops: retrying would keep posting a rejected password, which can
        lock the account.
        """
        failures = 0
        warned = False
        while True:
            reported = False

            def report(values: dict[str, WripliLiveValues]) -> None:
                nonlocal reported, warned
                reported = True
                if warned:
                    warned = False
                    _LOGGER.info("The live connection receives reports again")
                on_report(values)

            retry_after = 0.0
            try:
                await self._async_connection(macs(), report)
            except WripliApiClientAuthenticationError:
                _LOGGER.debug("The live connection stops: the portal rejected the sign-in")
                on_auth_failed()
                return
            except WripliApiClientRateLimitError as exception:
                _LOGGER.debug("The live connection ended: %r", exception)
                retry_after = exception.retry_after
            # HttpProcessingError: aiohttp's readline raises LineTooLong, which is no ClientError, for an overlong line.
            except (
                WripliApiClientError,
                aiohttp.ClientError,
                HttpProcessingError,
                _ConnectionEndedError,
                TimeoutError,
            ) as exception:
                _LOGGER.debug("The live connection ended: %r", exception)
            failures = 0 if reported else failures + 1
            if failures >= FAILURES_BEFORE_WARNING and not warned:
                warned = True
                _LOGGER.warning(
                    "The live connection keeps failing; current flow and capacity remaining are unknown until it "
                    "reports again"
                )
            await asyncio.sleep(max(min(RECONNECT_DELAY_MIN * 2**failures, RECONNECT_DELAY_MAX), retry_after))

    async def _async_connection(self, macs: list[str], on_report: ReportCallback) -> None:
        """
        Run one connection: negotiate, open the event stream, check the devices in, and read reports until it ends.

        Raises:
            _ConnectionEndedError: If the portal hands out no token, refuses the stream, ends it, or stops reporting.

        """
        negotiated = await self._request_json(
            hdrs.METH_GET, NEGOTIATE_PATH, params={"clientProtocol": PROTOCOL, "connectionData": CONNECTION_DATA}
        )
        if not isinstance(token := negotiated.get("ConnectionToken"), str):
            msg = "The negotiation carried no connection token"
            raise _ConnectionEndedError(msg)
        params = {
            "transport": "serverSentEvents",
            "clientProtocol": PROTOCOL,
            "connectionToken": token,
            "connectionData": CONNECTION_DATA,
        }
        try:
            async with self._session.get(
                f"{self._base_url}{CONNECT_PATH}",
                params=params,
                allow_redirects=False,
                timeout=aiohttp.ClientTimeout(total=None, sock_connect=SILENCE_TIMEOUT, sock_read=SILENCE_TIMEOUT),
            ) as stream:
                if stream.status != HTTPStatus.OK:
                    msg = f"The event stream answered with HTTP {stream.status}"
                    raise _ConnectionEndedError(msg)
                await self._async_read(stream, macs, params, on_report)
        finally:
            await self._async_abort(params)

    async def _async_read(
        self,
        stream: aiohttp.ClientResponse,
        macs: list[str],
        params: dict[str, str],
        on_report: ReportCallback,
    ) -> None:
        """
        Read the event stream, checking the devices in once it is initialized and again where one falls silent.

        Raises:
            _ConnectionEndedError: If the stream ends, or no device reported within REPORT_TIMEOUT.

        """
        connected = _now()
        # When each device last reported or was checked in, by MAC address in upper case.
        last_heard: dict[str, float] = {}
        call_ids = itertools.count()
        content = stream.content
        while True:
            async with asyncio.timeout(SILENCE_TIMEOUT):
                raw_line = await content.readline()
            if not raw_line:
                msg = "The portal ended the event stream"
                raise _ConnectionEndedError(msg)
            now = _now()
            line = raw_line.decode("utf-8", errors="replace").strip()
            if line.startswith("data:"):
                message = line.removeprefix("data:").strip()
                if message == "initialized":
                    await self._request(hdrs.METH_GET, START_PATH, params=params)
                    await self._async_check_in(macs, params, call_ids)
                    last_heard = dict.fromkeys((mac.upper() for mac in macs), now)
                elif reports := parse_live_values(message):
                    last_heard.update(dict.fromkeys(reports, now))
                    on_report(reports)
            silent = [mac for mac in macs if now - last_heard.get(mac.upper(), connected) > REPORT_TIMEOUT]
            if silent and len(silent) == len(macs):
                msg = f"No device reported for {REPORT_TIMEOUT} seconds"
                raise _ConnectionEndedError(msg)
            if silent:
                await self._async_check_in(silent, params, call_ids)
                last_heard.update(dict.fromkeys((mac.upper() for mac in silent), now))

    async def _async_check_in(self, macs: list[str], params: dict[str, str], call_ids: Iterator[int]) -> None:
        """Send each device the CheckIn call the portal's page sends."""
        for mac in macs:
            call = {"H": HUB, "M": CHECK_IN, "A": [mac], "I": next(call_ids)}
            await self._request(hdrs.METH_POST, SEND_PATH, params=params, data={"data": json.dumps(call)})

    async def _async_abort(self, params: dict[str, str]) -> None:
        """Tell the portal the connection is closed, so it does not keep it open until its own timeout."""
        try:
            async with asyncio.timeout(ABORT_TIMEOUT):
                await self._send(hdrs.METH_POST, ABORT_PATH, params=params)
        except (WripliApiClientError, TimeoutError) as exception:
            _LOGGER.debug("Closing the live connection failed: %s", exception)
