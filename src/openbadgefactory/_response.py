"""Turn HTTP responses into models, or into the matching exception.

This module only interprets responses; sending requests and retrying them is
the client's job. Every function here is pure, so it serves both the sync and
the async client.
"""

from __future__ import annotations

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import TYPE_CHECKING, Any, TypeVar

import pydantic

from . import exceptions as exc

if TYPE_CHECKING:
    import httpx

__all__ = ["decode_body", "parse_model", "raise_for_status", "retry_after"]

ModelT = TypeVar("ModelT", bound=pydantic.BaseModel)

#: Error statuses with a dedicated exception; 429 and 5xx are handled apart.
_STATUS_ERRORS: dict[int, type[exc.APIError]] = {
    400: exc.BadRequestError,
    401: exc.AuthenticationError,
    403: exc.PermissionDeniedError,
    404: exc.NotFoundError,
    409: exc.BadRequestError,
    422: exc.BadRequestError,
}

#: Longest piece of a non-JSON error body used as the exception message.
_MAX_TEXT_MESSAGE = 200


def decode_body(response: httpx.Response) -> Any:
    """Decode a response body: JSON when possible, otherwise text; ``None`` if empty."""
    if not response.content:
        return None

    try:
        return response.json()
    except ValueError:
        return response.text


def raise_for_status(response: httpx.Response) -> None:
    """Raise the matching :mod:`~openbadgefactory.exceptions` class unless the status is 2xx.

    Redirects count as errors too: the client does not follow them, so a 3xx
    means the API did not answer the request as documented.
    """
    if response.is_success:
        return

    status = response.status_code
    body = decode_body(response)
    details = _error_details(body)
    message = (
        details.get("message")
        or details.get("error")
        or _text_message(body)
        or response.reason_phrase
        or "HTTP error"
    )
    kwargs: dict[str, Any] = {
        "status_code": status,
        "body": body,
        "error": details.get("error"),
        "path": details.get("path"),
    }

    if status == 429:
        raise exc.RateLimitError(message, retry_after=retry_after(response), **kwargs)

    if status >= 500:
        raise exc.ServerError(message, **kwargs)

    raise _STATUS_ERRORS.get(status, exc.APIError)(message, **kwargs)


def retry_after(response: httpx.Response, *, now: datetime | None = None) -> float | None:
    """Seconds to wait according to the ``Retry-After`` header, if any.

    The header can hold either a number of seconds or an HTTP date (RFC 9110);
    ``now`` exists for tests.
    """
    value = response.headers.get("retry-after")

    if value is None:
        return None

    value = value.strip()

    try:
        return max(0.0, float(value))
    except ValueError:
        pass

    try:
        when = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None

    if when.tzinfo is None:  # a "-0000" zone means "UTC, origin unknown" (RFC 5322)
        when = when.replace(tzinfo=timezone.utc)

    current = now or datetime.now(timezone.utc)

    return max(0.0, (when - current).total_seconds())


def parse_model(body: Any, model: type[ModelT]) -> ModelT:
    """Validate a decoded body as ``model``.

    Works with generic models too, e.g. ``parse_model(body, Page[BadgeSummary])``.
    A body that does not match raises :class:`~openbadgefactory.ResponseValidationError`,
    with the pydantic error as ``__cause__``.
    """
    try:
        return model.model_validate(body)
    except pydantic.ValidationError as error:
        raise exc.ResponseValidationError(
            f"Unexpected response for {model.__name__}: {error.error_count()} validation "
            f"error(s), first: {_first_error(error)}",
            body=body,
        ) from error


def _error_details(body: Any) -> dict[str, str]:
    """Return the string fields of an ``ErrorResult`` body (``message``, ``error``, ``path``)."""
    if not isinstance(body, dict):
        return {}

    return {
        key: value
        for key in ("message", "error", "path")
        if isinstance(value := body.get(key), str) and value.strip()
    }


def _text_message(body: Any) -> str | None:
    if isinstance(body, str) and (text := body.strip()):
        return text[:_MAX_TEXT_MESSAGE]

    return None


def _first_error(error: pydantic.ValidationError) -> str:
    first = error.errors(include_url=False)[0]
    location = ".".join(str(part) for part in first["loc"]) or "<root>"

    return f"{location}: {first['msg']}"
