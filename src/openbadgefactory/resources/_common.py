"""Helpers shared by all resource namespaces."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any, TypeVar

from .._base_model import OBFModel

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Awaitable, Callable, Iterator, Mapping, Sequence
    from datetime import datetime

    from ..models import Page

__all__ = [
    "MAX_PAGE_SIZE",
    "apaginate",
    "check_emails",
    "check_id",
    "check_limit",
    "check_offset",
    "log_entry_filter",
    "paginate",
    "query",
    "timestamp",
]

T = TypeVar("T", bound=OBFModel)

#: Largest ``limit`` accepted by the OBF list endpoints (100 for badge images).
MAX_PAGE_SIZE = 1000

#: The ``id`` schema of the OBF spec, ASCII only: ids go into URL paths as-is.
_ID_PATTERN = re.compile(r"\w{1,100}", re.ASCII)


def check_id(value: str, name: str) -> str:
    """Return ``value`` if it is a valid OBF id, else raise :class:`ValueError`.

    Checking ids before building a path means a value like ``"../x"`` can never
    change which endpoint is called.
    """
    if not isinstance(value, str) or not _ID_PATTERN.fullmatch(value):
        raise ValueError(f"Invalid {name} {value!r}: expected 1-100 letters, digits or '_'")

    return value


def check_limit(limit: int, maximum: int = MAX_PAGE_SIZE) -> int:
    if not 1 <= limit <= maximum:
        raise ValueError(f"limit must be between 1 and {maximum}, got {limit}")

    return limit


def check_offset(offset: int) -> int:
    if offset < 0:
        raise ValueError(f"offset must be >= 0, got {offset}")

    return offset


def check_emails(emails: Sequence[str], name: str) -> list[str]:
    """Return ``emails`` as a list, refusing a bare string or an empty sequence.

    A bare string is a common mistake (``"a@b.it"`` instead of ``["a@b.it"]``)
    that would otherwise be read as a list of single characters.
    """
    if isinstance(emails, str):
        raise TypeError(f"{name} must be a list of e-mail addresses, not a string")

    result = list(emails)

    if not result:
        raise ValueError(f"{name} must contain at least one e-mail address")

    return result


def timestamp(value: datetime | int | None, name: str) -> int | None:
    """Convert a datetime to the Unix timestamp the API expects.

    Naive datetimes are refused: whether they mean UTC or local time is a guess
    that would silently shift issue and expiry dates.
    """
    if value is None or isinstance(value, int):
        if isinstance(value, int) and value < 0:
            raise ValueError(f"{name} must be >= 0, got {value}")

        return value

    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} must be timezone-aware, e.g. datetime(..., tzinfo=timezone.utc)")

    return int(value.timestamp())


#: Allowed by the spec for the ``log_entry`` search filter.
_LOG_ENTRY_FILTER = re.compile(r"[a-zA-Z0-9,:_-]{3, 100}")


def log_entry_filter(value: str | Mapping[str, str | int] | None) -> str | None:
    """Build the ``log_entry`` search filter, e.g. ``{"course_id": 123}`` -> ``"course_id:123"``."""
    if value is None:
        return None

    text = value if isinstance(value, str) else ",".join(f"{k}:{v}" for k, v in value.items())

    if not _LOG_ENTRY_FILTER.fullmatch(text):
        raise ValueError(
            f"Invalid log_entry filter {text!r}: expected 3-100 characters among "
            "letters, digits and ',:_-', e.g. 'course_id:123,group:a'"
        )

    return text


def query(**params: Any) -> dict[str, Any]:
    """Query parameters without the ``None`` values (left to the API defaults)."""
    return {key: value for key, value in params.items() if value is not None}


def paginate(fetch: Callable[[int, int], Page[T]], page_size: int) -> Iterator[T]:
    """Yield every item of a list endpoint, calling ``fetch(limit, offset)`` page by page."""
    offset = 0

    while True:
        page = fetch(page_size, offset)

        yield from page.items

        offset += len(page.items)

        if _is_last(page, page_size, offset):
            return


async def apaginate(
    fetch: Callable[[int, int], Awaitable[Page[T]]], page_size: int
) -> AsyncIterator[T]:
    """Async version of :func:`paginate`."""
    offset = 0

    while True:
        page = await fetch(page_size, offset)

        for item in page.items:
            yield item

        offset += len(page.items)

        if _is_last(page, page_size, offset):
            return


def _is_last(page: Page[Any], page_size: int, offset: int) -> bool:
    """Tell whether ``page`` is the last: it is short, or ``total`` has been reached."""
    if len(page.items) < page_size:
        return True

    return page.total is not None and offset >= page.total
