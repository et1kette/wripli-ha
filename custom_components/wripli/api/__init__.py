"""
API package for wripli.

Exception hierarchy:
    WripliApiClientError (base)
    ├── WripliApiClientCommunicationError (network/timeout)
    │   └── WripliApiClientRateLimitError (429, carries retry_after)
    └── WripliApiClientAuthenticationError (401/403)

The coordinator maps them onto ConfigEntryAuthFailed and UpdateFailed; nothing else
in the integration imports this package.
"""

from .client import (
    FAN_SPEEDS,
    WripliApiClient,
    WripliApiClientAuthenticationError,
    WripliApiClientCommunicationError,
    WripliApiClientError,
    WripliApiClientRateLimitError,
)

__all__ = [
    "FAN_SPEEDS",
    "WripliApiClient",
    "WripliApiClientAuthenticationError",
    "WripliApiClientCommunicationError",
    "WripliApiClientError",
    "WripliApiClientRateLimitError",
]
