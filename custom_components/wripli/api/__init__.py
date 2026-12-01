"""
API package for wripli.

Exception hierarchy:
    WripliApiClientError (base)
    ├── WripliApiClientCommunicationError (network, timeout, unexpected answer)
    │   ├── WripliApiClientRateLimitError (429, carries retry_after)
    │   └── WripliApiClientParseError (a portal page lost the shape the client reads)
    └── WripliApiClientAuthenticationError (login rejected)

The coordinator maps them onto ConfigEntryAuthFailed and UpdateFailed.
"""

from .client import WripliApiClient
from .exceptions import (
    WripliApiClientAuthenticationError,
    WripliApiClientCommunicationError,
    WripliApiClientError,
    WripliApiClientParseError,
    WripliApiClientRateLimitError,
)
from .parser import WripliDevice, WripliLiveValues

__all__ = [
    "WripliApiClient",
    "WripliApiClientAuthenticationError",
    "WripliApiClientCommunicationError",
    "WripliApiClientError",
    "WripliApiClientParseError",
    "WripliApiClientRateLimitError",
    "WripliDevice",
    "WripliLiveValues",
]
