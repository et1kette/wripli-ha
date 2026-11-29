"""Config flow schemas for the user, reconfigure and reauth steps."""

from collections.abc import Mapping
from typing import Any

import probatio

from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.helpers import selector

_EMAIL_SELECTOR = selector.TextSelector(
    selector.TextSelectorConfig(
        type=selector.TextSelectorType.EMAIL,
        autocomplete="username",
    ),
)
_PASSWORD_SELECTOR = selector.TextSelector(
    selector.TextSelectorConfig(
        type=selector.TextSelectorType.PASSWORD,
        autocomplete="current-password",
    ),
)


def get_user_schema(defaults: Mapping[str, Any] | None = None) -> probatio.Schema:
    """
    Build the schema for the user step.

    Args:
        defaults: Previously submitted values, used to pre-fill the form.

    Returns:
        The probatio schema for the credentials form.

    """
    defaults = defaults or {}
    return probatio.Schema(
        {
            probatio.Required(
                CONF_EMAIL,
                default=defaults.get(CONF_EMAIL, probatio.UNDEFINED),
            ): _EMAIL_SELECTOR,
            probatio.Required(CONF_PASSWORD): _PASSWORD_SELECTOR,
        },
    )


def get_password_schema() -> probatio.Schema:
    """
    Build the schema for the reconfigure and reauth steps, which keep the account and replace only its password.

    Returns:
        The probatio schema for the password form.

    """
    return probatio.Schema({probatio.Required(CONF_PASSWORD): _PASSWORD_SELECTOR})


__all__ = [
    "get_password_schema",
    "get_user_schema",
]
