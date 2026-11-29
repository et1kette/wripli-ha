"""Exceptions the Wripli API client raises."""


class WripliApiClientError(Exception):
    """Base exception to indicate a general API error."""


class WripliApiClientCommunicationError(WripliApiClientError):
    """Exception to indicate a communication error with the API."""


class WripliApiClientRateLimitError(WripliApiClientCommunicationError):
    """Exception to indicate the API asked for fewer requests."""

    def __init__(self, message: str, retry_after: float) -> None:
        """Keep the seconds the API asked to wait before the next request."""
        super().__init__(message)
        self.retry_after = retry_after


class WripliApiClientParseError(WripliApiClientCommunicationError):
    """Exception to indicate a portal page no longer has the shape the client reads."""


class WripliApiClientAuthenticationError(WripliApiClientError):
    """Exception to indicate an authentication error with the API."""
