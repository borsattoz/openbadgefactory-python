"""Synchronous and asynchronous clients for the Open Badge Factory API v2.

Both clients execute ``RequestSpec`` objects in the
same way; they only differ in how they send requests and how they sleep
between retries. Resource namespaces (badges, events...) build the specs.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, TypeVar

import anyio
import httpx

from . import exceptions as exc
from ._base import (
    DEFAULT_MAX_RETRIES,
    DEFAULT_MAX_RETRY_AFTER,
    DEFAULT_TIMEOUT,
    RawBody,
    RequestSpec,
    Settings,
)
from ._generated import V2ClientClientIdPingGetResponse
from ._response import decode_body, parse_model, raise_for_status
from .resources import AsyncBadges, AsyncEvents, Badges, Events

if TYPE_CHECKING:
    from collections.abc import Mapping
    from types import TracebackType

    from pydantic import SecretStr
    from typing_extensions import Self

__all__ = ["AsyncClient", "Client"]

T = TypeVar("T")

#: Transport errors raised before the request could reach the API.
_NOT_SENT_ERRORS = (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout)


def _wrap_transport_error(error: httpx.RequestError) -> exc.APIConnectionError:
    """Turn an httpx error into the library's own, keeping it as ``__cause__``."""
    message = str(error) or type(error).__name__

    if isinstance(error, httpx.TimeoutException):
        return exc.APITimeoutError(message)

    return exc.APIConnectionError(message)


class _BaseClient:
    """Configuration and helpers shared by ``Client`` and ``AsyncClient``."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._auth = settings.make_auth()

    @property
    def client_id(self) -> str:
        """Organisation id, part of most API paths."""
        return self._settings.client_id

    @property
    def base_url(self) -> str:
        """API host the client talks to."""
        return self._settings.base_url

    @property
    def api_consumer_id(self) -> str | None:
        """Label stored with the badges this client issues, if any."""
        return self._settings.api_consumer_id

    def __repr__(self) -> str:
        return f"{type(self).__name__}(client_id={self.client_id!r}, base_url={self.base_url!r})"

    def _ping_spec(self) -> RequestSpec[bool]:
        return RequestSpec("GET", f"/v2/client/{self.client_id}/ping", parse=_ping_result)

    def _build_request(
        self, http: httpx.Client | httpx.AsyncClient, spec: RequestSpec[T]
    ) -> httpx.Request:
        return http.build_request(
            spec.method,
            self._settings.url(spec.path),
            params=spec.params,
            json=spec.json,
            headers=_headers(self._settings, spec),
            timeout=self._settings.timeout,
        )

    def _retry_delay(
        self,
        error: exc.OBFError,
        spec: RequestSpec[T],
        attempt: int,
        *,
        request_sent: bool,
    ) -> float | None:
        """Seconds to wait before retrying, or ``None`` to give up."""
        retry = self._settings.retry

        if not retry.should_retry(
            error,
            method=spec.method,
            attempt=attempt,
            request_sent=request_sent,
            idempotent=spec.is_idempotent,
        ):
            return None

        retry_after = error.retry_after if isinstance(error, exc.RateLimitError) else None

        return retry.delay(attempt, retry_after)


class Client(_BaseClient):
    """Synchronous client for the Open Badge Factory REST API v2.

    Args:
        client_id: Your organisation id.
        client_secret: The API secret generated in *Admin tools > API*.
        base_url: API host; default ``https://openbadgefactory.com``
            (e.g. ``https://factory.cancred.ca`` for CanCred Factory).
        timeout: Seconds for each HTTP request.
        max_retries: Retries after a failed attempt (0 disables them).
        max_retry_after: Longest ``Retry-After`` to wait for before retrying.
        user_agent: Identifies your application in the ``User-Agent`` header.
        api_consumer_id: Label stored with every badge this client issues, to
            find them later (e.g. ``"moodle-plugin"``); default: no label.
        http_client: An ``httpx.Client`` to use (proxies, custom TLS...);
            it is not closed by [`close`][openbadgefactory.Client.close].

    Use it as a context manager, or call [`close`][openbadgefactory.Client.close]
    when done:

    ```python
    with Client("ORG123", "secret") as obf:
        obf.ping()
    ```

    """

    badges: Badges
    """Badge classes of your organisation."""

    events: Events
    """Issuing events: issue badges, search events and recipients, revoke, evidence."""

    def __init__(
        self,
        client_id: str,
        client_secret: str | SecretStr,
        *,
        base_url: str | None = None,
        timeout: float = DEFAULT_TIMEOUT,
        max_retries: int = DEFAULT_MAX_RETRIES,
        max_retry_after: float = DEFAULT_MAX_RETRY_AFTER,
        user_agent: str | None = None,
        api_consumer_id: str | None = None,
        http_client: httpx.Client | None = None,
    ) -> None:
        settings = Settings.resolve(
            client_id=client_id,
            client_secret=client_secret,
            base_url=base_url,
            timeout=timeout,
            max_retries=max_retries,
            max_retry_after=max_retry_after,
            user_agent=user_agent,
            api_consumer_id=api_consumer_id,
        )

        self._init(settings, http_client)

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
        http_client: httpx.Client | None = None,
    ) -> Self:
        """Create a client from ``OBF_CLIENT_ID``, ``OBF_CLIENT_SECRET`` and ``OBF_BASE_URL``.

        ``environ`` defaults to ``os.environ``; the other arguments are the
        same as the constructor's.
        """
        settings = Settings.from_env(
            environ,
            base_url=base_url,
            timeout=timeout,
            max_retries=max_retries,
            max_retry_after=max_retry_after,
            user_agent=user_agent,
            api_consumer_id=api_consumer_id,
        )

        client = cls.__new__(cls)
        client._init(settings, http_client)

        return client

    def _init(self, settings: Settings, http_client: httpx.Client | None) -> None:
        _BaseClient.__init__(self, settings)

        self._owns_http = http_client is None
        self._http = http_client or httpx.Client(timeout=settings.timeout)
        self.badges = Badges(self)
        self.events = Events(self)

    def ping(self) -> bool:
        """Check that the API is reachable and the credentials work.

        Returns the ``success`` flag of the API's answer; failures raise, e.g.
        [`AuthenticationError`][openbadgefactory.exceptions.AuthenticationError]
        for wrong credentials.
        """
        return self._execute(self._ping_spec())

    def close(self) -> None:
        """Close the connection, unless the ``httpx.Client`` was passed in."""
        if self._owns_http:
            self._http.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()

    def _execute(self, spec: RequestSpec[T]) -> T:
        attempt = 0

        while True:
            try:
                return self._attempt(spec)
            except _Retryable as retryable:
                delay = self._retry_delay(
                    retryable.error, spec, attempt, request_sent=retryable.request_sent
                )

                if delay is None:
                    raise retryable.error from retryable.error.__cause__

                self._sleep(delay)

                attempt += 1

    def _attempt(self, spec: RequestSpec[T]) -> T:
        request = self._build_request(self._http, spec)

        try:
            response = self._http.send(request, auth=self._auth)
        except httpx.RequestError as error:
            raise _Retryable(
                _cause(_wrap_transport_error(error), error),
                request_sent=not isinstance(error, _NOT_SENT_ERRORS),
            ) from None
        except exc.OBFError as error:
            # Raised by the auth flow: the token could not be obtained, so the
            # request itself was never sent.
            raise _Retryable(error, request_sent=False) from None

        try:
            raise_for_status(response)
        except exc.OBFError as error:
            raise _Retryable(error, request_sent=True) from None

        return spec.parse(_read_body(spec, response))

    @staticmethod
    def _sleep(seconds: float) -> None:
        time.sleep(seconds)


class AsyncClient(_BaseClient):
    """Asynchronous client for the Open Badge Factory REST API v2.

    Same arguments as [`Client`][openbadgefactory.Client], with an
    ``httpx.AsyncClient`` as ``http_client``. Use it as an async context
    manager, or ``await aclose()`` when done:

    ```python
    async with AsyncClient("ORG123", "secret") as obf:
        await obf.ping()
    ```

    """

    badges: AsyncBadges
    """Badge classes of your organisation."""

    events: AsyncEvents
    """Issuing events: issue badges, search events and recipients, revoke, evidence."""

    def __init__(
        self,
        client_id: str,
        client_secret: str | SecretStr,
        *,
        base_url: str | None = None,
        timeout: float = DEFAULT_TIMEOUT,
        max_retries: int = DEFAULT_MAX_RETRIES,
        max_retry_after: float = DEFAULT_MAX_RETRY_AFTER,
        user_agent: str | None = None,
        api_consumer_id: str | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        settings = Settings.resolve(
            client_id=client_id,
            client_secret=client_secret,
            base_url=base_url,
            timeout=timeout,
            max_retries=max_retries,
            max_retry_after=max_retry_after,
            user_agent=user_agent,
            api_consumer_id=api_consumer_id,
        )

        self._init(settings, http_client)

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
        http_client: httpx.AsyncClient | None = None,
    ) -> Self:
        """Create a client from ``OBF_CLIENT_ID``, ``OBF_CLIENT_SECRET`` and ``OBF_BASE_URL``."""
        settings = Settings.from_env(
            environ,
            base_url=base_url,
            timeout=timeout,
            max_retries=max_retries,
            max_retry_after=max_retry_after,
            user_agent=user_agent,
            api_consumer_id=api_consumer_id,
        )

        client = cls.__new__(cls)
        client._init(settings, http_client)

        return client

    def _init(self, settings: Settings, http_client: httpx.AsyncClient | None) -> None:
        _BaseClient.__init__(self, settings)

        self._owns_http = http_client is None
        self._http = http_client or httpx.AsyncClient(timeout=settings.timeout)
        self.badges = AsyncBadges(self)
        self.events = AsyncEvents(self)

    async def ping(self) -> bool:
        """Check that the API is reachable and the credentials work."""
        return await self._execute(self._ping_spec())

    async def aclose(self) -> None:
        """Close the connection, unless the ``httpx.AsyncClient`` was passed in."""
        if self._owns_http:
            await self._http.aclose()

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        await self.aclose()

    async def _execute(self, spec: RequestSpec[T]) -> T:
        attempt = 0

        while True:
            try:
                return await self._attempt(spec)
            except _Retryable as retryable:
                delay = self._retry_delay(
                    retryable.error, spec, attempt, request_sent=retryable.request_sent
                )

                if delay is None:
                    raise retryable.error from retryable.error.__cause__

                await self._sleep(delay)

                attempt += 1

    async def _attempt(self, spec: RequestSpec[T]) -> T:
        request = self._build_request(self._http, spec)

        try:
            response = await self._http.send(request, auth=self._auth)
        except httpx.RequestError as error:
            raise _Retryable(
                _cause(_wrap_transport_error(error), error),
                request_sent=not isinstance(error, _NOT_SENT_ERRORS),
            ) from None
        except exc.OBFError as error:
            raise _Retryable(error, request_sent=False) from None

        try:
            raise_for_status(response)
        except exc.OBFError as error:
            raise _Retryable(error, request_sent=True) from None

        return spec.parse(_read_body(spec, response))

    @staticmethod
    async def _sleep(seconds: float) -> None:
        await anyio.sleep(seconds)


def _headers(settings: Settings, spec: RequestSpec[T]) -> dict[str, str]:
    headers = settings.headers

    if spec.accept:
        headers["Accept"] = spec.accept

    return headers


def _read_body(spec: RequestSpec[T], response: httpx.Response) -> object:
    """Body handed to ``spec.parse``: raw bytes when asked for, else decoded."""
    if spec.raw:
        return RawBody(response.content, response.headers.get("content-type", ""))

    return decode_body(response)


def _ping_result(body: object) -> bool:
    """Read the ping answer: ``{"success": bool}``; an empty 200 also means success."""
    if body is None:
        return True

    return parse_model(body, V2ClientClientIdPingGetResponse).success is not False


class _Retryable(Exception):
    """Carries a failed attempt from ``_attempt`` to the retry loop."""

    def __init__(self, error: exc.OBFError, *, request_sent: bool) -> None:
        super().__init__(str(error))

        self.error = error
        self.request_sent = request_sent


def _cause(error: exc.OBFError, cause: BaseException) -> exc.OBFError:
    """Attach ``cause`` as ``__cause__`` (like ``raise ... from cause``) and return ``error``."""
    error.__cause__ = cause

    return error
