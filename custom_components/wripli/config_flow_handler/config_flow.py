"""Config flow for wripli — user setup, reconfigure and reauth."""

from typing import Any

from custom_components.wripli.api import WripliApiClientAuthenticationError, WripliApiClientCommunicationError
from custom_components.wripli.const import DOMAIN, LOGGER
from homeassistant import config_entries
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.loader import async_get_loaded_integration

from .schemas import get_password_schema, get_user_schema
from .validators import validate_credentials


class WripliConfigFlowHandler(config_entries.ConfigFlow, domain=DOMAIN):
    """
    Handle the config flow for wripli.

    The portal exposes no account ID and an email address is not an acceptable unique ID, so entries carry none; a second
    entry for the same email is refused by matching the entry data instead.
    """

    VERSION = 1

    async def async_step_user(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """
        Handle a flow started by the user.

        Returns:
            The form, or the created config entry.

        """
        errors: dict[str, str] = {}

        if user_input is not None:
            user_input = {**user_input, CONF_EMAIL: user_input[CONF_EMAIL].strip().lower()}
            self._async_abort_entries_match({CONF_EMAIL: user_input[CONF_EMAIL]})
            errors = await self._async_validate(user_input[CONF_EMAIL], user_input[CONF_PASSWORD])
            if not errors:
                return self.async_create_entry(title=user_input[CONF_EMAIL], data=user_input)

        integration = async_get_loaded_integration(self.hass, DOMAIN)

        return self.async_show_form(
            step_id="user",
            data_schema=get_user_schema(user_input),
            errors=errors,
            description_placeholders={
                "documentation_url": integration.documentation or "",
            },
        )

    async def async_step_reconfigure(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """
        Replace the password of an existing entry.

        Returns:
            The form, or the abort that follows the entry update.

        """
        return await self._async_step_password(self._get_reconfigure_entry(), "reconfigure", user_input)

    async def async_step_reauth(
        self,
        entry_data: dict[str, Any],
    ) -> config_entries.ConfigFlowResult:
        """
        Start reauthentication after the coordinator reported rejected credentials.

        Returns:
            The result of the reauth_confirm step.

        """
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """
        Collect and verify a new password.

        Returns:
            The form, or the abort that follows the entry update.

        """
        return await self._async_step_password(self._get_reauth_entry(), "reauth_confirm", user_input)

    async def _async_step_password(
        self,
        entry: config_entries.ConfigEntry,
        step_id: str,
        user_input: dict[str, Any] | None,
    ) -> config_entries.ConfigFlowResult:
        """
        Show the password form for an entry, then verify and store the new password.

        Returns:
            The form, or the abort that follows the entry update.

        """
        email = entry.data[CONF_EMAIL]
        errors: dict[str, str] = {}

        if user_input is not None:
            errors = await self._async_validate(email, user_input[CONF_PASSWORD])
            if not errors:
                return self.async_update_reload_and_abort(entry, data_updates=user_input)

        return self.async_show_form(
            step_id=step_id,
            data_schema=get_password_schema(),
            errors=errors,
            description_placeholders={"email": email},
        )

    async def _async_validate(self, email: str, password: str) -> dict[str, str]:
        """
        Sign in with the submitted credentials.

        Returns:
            An empty dict when they work, otherwise the errors for the form.

        """
        try:
            await validate_credentials(self.hass, email=email, password=password)
        except WripliApiClientAuthenticationError:
            return {"base": "invalid_auth"}
        except WripliApiClientCommunicationError:
            return {"base": "cannot_connect"}
        except Exception:  # noqa: BLE001 - Anything unexpected still has to reach the form.
            LOGGER.exception("Unexpected exception")
            return {"base": "unknown"}

        return {}


__all__ = ["WripliConfigFlowHandler"]
