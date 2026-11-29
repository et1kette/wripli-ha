"""Credential validation for the config flow."""

from typing import TYPE_CHECKING

from custom_components.wripli.api import WripliApiClient
from homeassistant.helpers.aiohttp_client import async_create_clientsession

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant


async def validate_credentials(hass: HomeAssistant, email: str, password: str) -> None:
    """
    Sign in to the portal with the credentials, on a session that is discarded afterwards.

    Args:
        hass: The Home Assistant instance.
        email: The account's email address.
        password: The account's password.

    Raises:
        WripliApiClientAuthenticationError: If the portal rejects the credentials.
        WripliApiClientCommunicationError: If the portal cannot be reached.
        WripliApiClientError: For any other portal failure.

    """
    session = async_create_clientsession(hass, auto_cleanup=False)
    try:
        await WripliApiClient(email=email, password=password, session=session).async_login()
    finally:
        session.detach()


__all__ = ["validate_credentials"]
