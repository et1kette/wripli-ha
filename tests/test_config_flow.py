"""Tests for setting up an account and replacing its password."""

from collections.abc import Callable
from unittest.mock import patch

import pytest
from pytest_homeassistant.common import MockConfigEntry, load_fixture
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

from custom_components.wripli import async_setup_entry
from custom_components.wripli.api.client import BASE_URL, LOGIN_PATH
from custom_components.wripli.const import DOMAIN
from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

EMAIL = "owner@example.com"
SETUP_ENTRY = "custom_components.wripli.async_setup_entry"


async def test_user_flow_creates_the_entry(hass: HomeAssistant, mock_api: AiohttpClientMocker) -> None:
    """Credentials the portal accepts create an entry named after the normalised email address."""
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    with patch(SETUP_ENTRY, return_value=True):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_EMAIL: " Owner@Example.com ", CONF_PASSWORD: "secret"},
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == EMAIL
    assert result["data"] == {CONF_EMAIL: EMAIL, CONF_PASSWORD: "secret"}


@pytest.mark.parametrize(
    ("login", "error"),
    [
        pytest.param({"status": 200, "text": "login.html"}, "invalid_auth", id="rejected"),
        pytest.param({"status": 503}, "cannot_connect", id="portal_down"),
    ],
)
async def test_user_flow_reports_a_failed_login(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_portal: Callable[..., None],
    login: dict[str, object],
    error: str,
) -> None:
    """A login the portal refuses or cannot answer keeps the form open with the matching error."""
    text = login.get("text")
    aioclient_mock.post(
        f"{BASE_URL}{LOGIN_PATH}",
        status=login["status"],
        text=load_fixture(str(text)) if text else None,
    )
    mock_portal()

    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_EMAIL: EMAIL, CONF_PASSWORD: "wrong"},
    )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}


@pytest.mark.usefixtures("init_integration")
async def test_user_flow_refuses_an_account_twice(hass: HomeAssistant) -> None:
    """The same email address, in any case, cannot be added a second time."""
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_EMAIL: EMAIL.upper(), CONF_PASSWORD: "secret"},
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


@pytest.mark.parametrize(
    ("start_flow", "reason"),
    [
        ("start_reauth_flow", "reauth_successful"),
        ("start_reconfigure_flow", "reconfigure_successful"),
    ],
)
async def test_new_password_reloads_once(
    init_integration: MockConfigEntry,
    hass: HomeAssistant,
    start_flow: str,
    reason: str,
) -> None:
    """A new password keeps the account and takes effect through the flow's own reload."""
    with patch(SETUP_ENTRY, wraps=async_setup_entry) as setup_entry:
        result = await getattr(init_integration, start_flow)(hass)
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_PASSWORD: "new-secret"})
        await hass.async_block_till_done()

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == reason
    assert init_integration.data == {CONF_EMAIL: EMAIL, CONF_PASSWORD: "new-secret"}
    assert setup_entry.call_count == 1
