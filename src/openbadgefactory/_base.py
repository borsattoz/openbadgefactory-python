"""Settings, retry policy and request description shared by both clients.

Nothing here performs I/O: the sync and async clients only differ in how they
send a :class:`RequestSpec` and how they wait between retries.
"""

from __future__ import annotations

import os
import random
import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Generic, TypeVar
from urllib.parse import urlsplit

from pydantic import SecretStr

from . import exceptions as exc
from ._auth import TOKEN_PATH, ClientCredentialsAuth
from ._spec import API_SPEC_VERSION
from ._version import __version__

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping


__all__ = [
    "DEFAULT_BASE_URL",
    "DEFAULT_MAX_RETRIES",
    "DEFAULT_MAX_RETRY_AFTER",
    "DEFAULT_TIMEOUT",
    "USER_AGENT",
    "RawBody",
    "RequestSpec",
    "RetryPolicy",
    "Settings",
]

DEFAULT_BASE_URL = "https://openbadgefactory.com"
DEFAULT_TIMEOUT = 30.0
DEFAULT_MAX_RETRIES = 2
DEFAULT_MAX_RETRY_AFTER = 60.0

ENV_CLIENT_ID = "OBF_CLIENT_ID"
ENV_CLIENT_SECRET = "OBF_CLIENT_SECRET"  # noqa: S105 - name of a variable, not a secret
ENV_BASE_URL = "OBF_BASE_URL"

USER_AGENT = f"openbadgefactory-python/{__version__} (obf-api-spec/{API_SPEC_VERSION})"

#: Same pattern as the ``id`` schema of the OBF spec. Checking it up front gives
#: a clear error and guarantees the id can be put in URL paths unescaped.
_CLIENT_ID_PATTERN = re.compile(r"\w{1,100}", re.ASCII)

IDEMPOTENT_METHODS = frozenset({"GET", "HEAD", "OPTIONS", "PUT", "DELETE"})

T = TypeVar("T")


@dataclass(frozen=True)
class RequestSpec(Generic[T]):
    """A fully described API call: the clients send it, ``parse`` builds the result.

    ``parse`` receives the decoded body (JSON or text), or a :class:`RawBody`
    when ``raw`` is set, e.g. for images. ``accept`` replaces the default
    ``Accept: application/json`` header. ``idempotent`` overrides the guess
    made from the HTTP method, for endpoints that do not follow HTTP semantics.
    """

    method: str
    path: str
    parse: Callable[[Any], T]
    params: Mapping[str, Any] | None = None
    json: Any = None
    accept: str | None = None
    raw: bool = False
    idempotent: bool | None = None

    @property
    def is_idempotent(self) -> bool:
        """Whether sending the request twice has the same effect as sending it once."""
        if self.idempotent is not None:
            return self.idempotent

        return self.method.upper() in IDEMPOTENT_METHODS


@dataclass(frozen=True)
class RawBody:
    """Undecoded response body, passed to ``RequestSpec.parse`` when ``raw`` is set."""

    content: bytes
    content_type: str


@dataclass(frozen=True)
class RetryPolicy:
    """When to retry a failed request, and how long to wait.

    A request is retried only when that cannot cause an operation to happen
    twice: always if it never reached the API, otherwise only for idempotent
    methods, or for 429 (the API refused it without processing it).

    A ``Retry-After`` sent by the API is always honoured exactly: retrying
    earlier would only hit the limit again. If it asks to wait longer than
    ``max_retry_after``, the error is raised instead of blocking the caller.
    """

    max_retries: int = DEFAULT_MAX_RETRIES
    backoff_factor: float = 0.5
    #: Upper bound of the exponential backoff (not of ``Retry-After``).
    max_backoff: float = 8.0
    #: Longest ``Retry-After`` the client waits for by itself.
    max_retry_after: float = DEFAULT_MAX_RETRY_AFTER
    jitter: Callable[[], float] = field(default=random.random, repr=False)

    def __post_init__(self) -> None:
        if self.max_retries < 0:
            raise ValueError("max_retries must be >= 0")

    def should_retry(
        self,
        error: exc.OBFError,
        *,
        method: str,
        attempt: int,
        request_sent: bool,
        idempotent: bool | None = None,
    ) -> bool:
        """Tell whether to retry after ``error`` on the given 0-based ``attempt``.

        ``request_sent`` is False when the request surely did not reach the
        API, e.g. the connection failed or the token could not be obtained.
        ``idempotent`` overrides the guess made from ``method``.
        """
        if attempt >= self.max_retries:
            return False

        if isinstance(error, exc.RateLimitError):
            return error.retry_after is None or error.retry_after <= self.max_retry_after

        if not isinstance(error, (exc.APIConnectionError, exc.ServerError)):
            return False

        if idempotent is None:
            idempotent = method.upper() in IDEMPOTENT_METHODS

        return not request_sent or idempotent

    def delay(self, attempt: int, retry_after: float | None = None) -> float:
        """Seconds to wait before retry number ``attempt + 1``.

        The server's ``Retry-After`` when given (:meth:`should_retry` already
        refused values above ``max_retry_after``), otherwise exponential
        backoff with jitter, up to ``max_backoff``.
        """
        if retry_after is not None:
            return max(0.0, retry_after)

        base = self.backoff_factor * 2.0**attempt

        return min(base * (1 + self.jitter()), self.max_backoff)


@dataclass(frozen=True)
class Settings:
    """Validated client configuration."""

    client_id: str
    client_secret: SecretStr
    base_url: str
    timeout: float
    retry: RetryPolicy
    user_agent: str = USER_AGENT
    api_consumer_id: str | None = None

    @classmethod
    def resolve(
        cls,
        *,
        client_id: str,
        client_secret: str | SecretStr,
        base_url: str | None = None,
        timeout: float = DEFAULT_TIMEOUT,
        max_retries: int = DEFAULT_MAX_RETRIES,
        max_retry_after: float = DEFAULT_MAX_RETRY_AFTER,
        user_agent: str | None = None,
        api_consumer_id: str | None = None,
    ) -> Settings:
        """Validate explicit arguments; the environment is never read here.

        Args:
            client_id: Organisation id.
            client_secret: API secret generated in *Admin tools > API*.
            base_url: API host; default openbadgefactory.com.
            timeout: Seconds for each HTTP request.
            max_retries: Retries after the first attempt (0 disables them).
            max_retry_after: Longest ``Retry-After`` to wait for before retrying;
                longer waits raise :class:`~openbadgefactory.RateLimitError`.
            user_agent: Identifies your application; appended to the library's
                own ``User-Agent``, never replacing it.
            api_consumer_id: Label stored with every badge this client issues,
                to find them later (e.g. ``"moodle-plugin"``); ``None`` sends no label.

        """
        if not client_id or not client_secret:  # an empty SecretStr is falsy too
            raise exc.OBFError("Missing credentials: client_id and client_secret are required")

        if not _CLIENT_ID_PATTERN.fullmatch(client_id):
            raise exc.OBFError(
                f"Invalid client_id {client_id!r}: expected 1-100 letters, digits or '_'"
            )

        if timeout <= 0:
            raise ValueError("timeout must be > 0")

        if max_retry_after < 0:
            raise ValueError("max_retry_after must be >= 0")

        if api_consumer_id is not None and not api_consumer_id.strip():
            raise ValueError("api_consumer_id must not be empty; use None for no label")

        return cls(
            client_id=client_id,
            client_secret=(
                client_secret if isinstance(client_secret, SecretStr) else SecretStr(client_secret)
            ),
            base_url=_normalize_base_url(base_url or DEFAULT_BASE_URL),
            timeout=timeout,
            retry=RetryPolicy(max_retries=max_retries, max_retry_after=max_retry_after),
            user_agent=f"{USER_AGENT} {user_agent.strip()}" if user_agent else USER_AGENT,
            api_consumer_id=api_consumer_id.strip() if api_consumer_id else None,
        )

    @classmethod
    def from_env(
        cls,
        environ: Mapping[str, str] | None = None,
        *,
        base_url: str | None = None,
        timeout: float = DEFAULT_TIMEOUT,
        max_retries: int = DEFAULT_MAX_RETRIES,
        max_retry_after: float = DEFAULT_MAX_RETRY_AFTER,
        user_agent: str | None = None,
        api_consumer_id: str | None = None,
    ) -> Settings:
        """Read ``OBF_CLIENT_ID``, ``OBF_CLIENT_SECRET`` and ``OBF_BASE_URL``.

        Credentials always come from the environment together; an explicit
        ``base_url`` wins over ``OBF_BASE_URL``. ``environ`` defaults to
        ``os.environ`` (pass a dict to read e.g. an already parsed ``.env``).
        """
        env = os.environ if environ is None else environ
        client_id = env.get(ENV_CLIENT_ID, "")
        client_secret = env.get(ENV_CLIENT_SECRET, "")
        missing = [
            name
            for name, value in ((ENV_CLIENT_ID, client_id), (ENV_CLIENT_SECRET, client_secret))
            if not value
        ]

        if missing:
            raise exc.OBFError(f"Missing environment variables: {', '.join(missing)}")

        return cls.resolve(
            client_id=client_id,
            client_secret=client_secret,
            base_url=base_url or env.get(ENV_BASE_URL) or None,
            timeout=timeout,
            max_retries=max_retries,
            max_retry_after=max_retry_after,
            user_agent=user_agent,
            api_consumer_id=api_consumer_id,
        )

    @property
    def token_url(self) -> str:
        return f"{self.base_url}{TOKEN_PATH}"

    @property
    def headers(self) -> dict[str, str]:
        """Headers sent with every API request."""
        return {"Accept": "application/json", "User-Agent": self.user_agent}

    def url(self, path: str) -> str:
        """Absolute URL of an API path (which must start with ``/``)."""
        if not path.startswith("/"):
            raise ValueError(f"API paths must start with '/': {path!r}")

        return f"{self.base_url}{path}"

    def make_auth(self) -> ClientCredentialsAuth:
        return ClientCredentialsAuth(
            self.client_id,
            self.client_secret,
            self.token_url,
            headers={"User-Agent": self.user_agent},
        )


def _normalize_base_url(url: str) -> str:
    """Check that ``url`` is an absolute http(s) URL and drop any trailing ``/``."""
    parts = urlsplit(url.strip())

    if parts.scheme not in ("http", "https") or not parts.netloc:
        raise ValueError(f"base_url must be an absolute http(s) URL, got {url!r}")

    if parts.query or parts.fragment:
        raise ValueError(f"base_url must not contain a query or fragment, got {url!r}")

    return url.strip().rstrip("/")
