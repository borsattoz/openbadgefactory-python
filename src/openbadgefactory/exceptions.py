"""Exceptions raised by the Open Badge Factory client.

Every error raised by this library derives from
[`OBFError`][openbadgefactory.exceptions.OBFError], so callers can catch a single
type; ``httpx`` and ``pydantic`` exceptions never leak out (they are kept as
``__cause__`` for debugging).

Hierarchy:

```text
OBFError
├── APIConnectionError            the API could not be reached
│   └── APITimeoutError           ... because the request timed out
├── ResponseValidationError       the API answered, but not as the spec says
└── APIError                      the API answered with an HTTP error
    ├── BadRequestError           400, 409, 422
    ├── AuthenticationError       401
    ├── PermissionDeniedError     403
    ├── NotFoundError             404
    ├── RateLimitError            429
    └── ServerError               5xx
```

Other error statuses raise [`APIError`][openbadgefactory.exceptions.APIError] itself.
"""

from __future__ import annotations

from typing import Any

__all__ = [
    "APIConnectionError",
    "APIError",
    "APITimeoutError",
    "AuthenticationError",
    "BadRequestError",
    "NotFoundError",
    "OBFError",
    "PermissionDeniedError",
    "RateLimitError",
    "ResponseValidationError",
    "ServerError",
]


class OBFError(Exception):
    """Base class for all errors raised by this library."""

    def __reduce__(self) -> str | tuple[Any, ...]:
        # The default pickling calls ``cls(*self.args)``, which fails for
        # subclasses with keyword-only arguments; restore the state directly so
        # errors survive multiprocessing, task queues and caches.
        return (_restore, (type(self), self.args, self.__dict__))


def _restore(cls: type[OBFError], args: tuple[Any, ...], state: dict[str, Any]) -> OBFError:
    error = cls.__new__(cls)
    error.args = args
    error.__dict__.update(state)

    return error


class APIConnectionError(OBFError):
    """The API could not be reached (DNS, TLS, connection refused or reset...)."""


class APITimeoutError(APIConnectionError):
    """The request timed out."""


class ResponseValidationError(OBFError):
    """The API answered successfully, but the body does not match the models.

    Usually the API returned data the pinned OpenAPI spec does not allow. The
    original ``pydantic.ValidationError`` is available as ``__cause__``.
    """

    def __init__(self, message: str, *, body: Any = None) -> None:
        super().__init__(message)

        self.message = message
        #: The decoded response body that failed validation.
        self.body = body


class APIError(OBFError):
    """The API answered with an HTTP error status.

    ``error``, ``message`` and ``path`` come from the API's ``ErrorResult``
    body when present; the full decoded body is always kept in ``body``.
    """

    def __init__(
        self,
        message: str,
        *,
        status_code: int,
        body: Any = None,
        error: str | None = None,
        path: str | None = None,
    ) -> None:
        super().__init__(message)

        self.message = message
        #: HTTP status code of the response.
        self.status_code = status_code
        #: Decoded response body (JSON when possible, otherwise text).
        self.body = body
        #: Short error name from the API, e.g. ``"Not Found"``.
        self.error = error
        #: Request path the API reports the error for.
        self.path = path

    def __str__(self) -> str:
        return f"[{self.status_code}] {self.message}"


class BadRequestError(APIError):
    """The API rejected the request as invalid (HTTP 400, 409 or 422)."""


class AuthenticationError(APIError):
    """Missing, invalid or expired credentials (HTTP 401)."""


class PermissionDeniedError(APIError):
    """The credentials are valid but not allowed to do this (HTTP 403)."""


class NotFoundError(APIError):
    """The resource does not exist (HTTP 404)."""


class RateLimitError(APIError):
    """Too many requests (HTTP 429)."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int,
        body: Any = None,
        error: str | None = None,
        path: str | None = None,
        retry_after: float | None = None,
    ) -> None:
        super().__init__(message, status_code=status_code, body=body, error=error, path=path)
        #: Seconds to wait before retrying, from the ``Retry-After`` header.
        self.retry_after = retry_after


class ServerError(APIError):
    """The server failed to process the request (HTTP 5xx)."""
