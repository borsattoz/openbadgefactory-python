"""OAuth2 *client credentials* authentication for httpx.

The access token is requested on the first API call, cached, and renewed
shortly before it expires. If the API still answers 401 (e.g. the token was
revoked), the token is renewed once and the request sent again.

Credentials travel only in the form body of the token request: OBF documents
HTTP Basic auth too, but it does not work in practice.

One :class:`ClientCredentialsAuth` serves both the sync and the async client:
locks make concurrent requests share a single token renewal.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING

import anyio
import httpx
from pydantic import SecretStr

from . import exceptions as exc
from ._generated import OAuth2AccessToken
from ._response import decode_body, parse_model, raise_for_status

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable, Generator, Mapping

__all__ = ["TOKEN_PATH", "ClientCredentialsAuth"]

TOKEN_PATH = "/v2/client/oauth2/token"  # noqa: S105 - a URL path, not a secret

#: Renew the token this many seconds before it expires...
EXPIRY_MARGIN = 60.0
#: ...but never later than this fraction of its lifetime (for short-lived tokens).
MAX_MARGIN_FRACTION = 0.5
#: Lifetime assumed when the token response has no ``expires_in``. Deliberately
#: short (OBF tokens last hours): renewing early is cheap, using an expired token is not.
DEFAULT_TOKEN_LIFETIME = 600.0


@dataclass(frozen=True)
class _Token:
    value: SecretStr
    renew_at: float

    def is_fresh(self, now: float) -> bool:
        return now < self.renew_at


class ClientCredentialsAuth(httpx.Auth):
    """httpx auth flow for the OBF OAuth2 client credentials grant.

    Args:
        client_id: Your organisation id.
        client_secret: The API secret generated in *Admin tools > API*.
        token_url: Absolute URL of the token endpoint.
        headers: Extra headers for the token request (e.g. ``User-Agent``):
            requests made by an auth flow do not get the client's default headers.
        clock: Monotonic clock, replaceable in tests.

    """

    requires_request_body = False
    requires_response_body = False

    def __init__(
        self,
        client_id: str,
        client_secret: SecretStr,
        token_url: str,
        *,
        headers: Mapping[str, str] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._client_id = client_id
        self._client_secret = client_secret
        self._token_url = token_url
        self._headers = dict(headers or {})
        self._clock = clock
        self._token: _Token | None = None
        self._sync_lock = threading.Lock()
        # anyio.Lock is not bound to an event loop until used, and works with
        # both asyncio and trio (like httpx itself).
        self._async_lock = anyio.Lock()

    def __repr__(self) -> str:  # never expose the secret
        return f"{type(self).__name__}(client_id={self._client_id!r})"

    def invalidate(self) -> None:
        """Forget the cached token: the next request fetches a new one."""
        self._token = None

    def _needs_token(self, used: _Token | None = None) -> bool:
        """Tell whether a token must be fetched.

        ``used`` is the token a request was rejected with: if another request
        already replaced it, the new token is reused instead of fetching yet
        another one.
        """
        token = self._token

        if token is None:
            return True

        if used is not None and token is used:
            return True

        return not token.is_fresh(self._clock())

    def _token_request(self) -> httpx.Request:
        return httpx.Request(
            "POST",
            self._token_url,
            data={
                "grant_type": "client_credentials",
                "client_id": self._client_id,
                "client_secret": self._client_secret.get_secret_value(),
            },
            headers={**self._headers, "Accept": "application/json"},
        )

    def _store_token(self, response: httpx.Response) -> None:
        """Validate the token response (body already read) and cache the token."""
        if response.status_code in (400, 401, 403):
            # Rejected credentials: whatever the exact status, for the caller
            # this is an authentication problem.
            raise exc.AuthenticationError(
                "Unable to obtain an access token: check client_id and client_secret",
                status_code=response.status_code,
                body=decode_body(response),
            )

        raise_for_status(response)  # 429, 5xx...: the usual exceptions

        body = decode_body(response)
        payload = parse_model(body, OAuth2AccessToken)

        if not payload.access_token:
            raise exc.ResponseValidationError("Token response without access_token", body=body)

        lifetime = float(payload.expires_in or DEFAULT_TOKEN_LIFETIME)
        margin = min(EXPIRY_MARGIN, lifetime * MAX_MARGIN_FRACTION)
        self._token = _Token(
            value=SecretStr(payload.access_token),
            renew_at=self._clock() + lifetime - margin,
        )

    def _authorize(self, request: httpx.Request) -> _Token:
        token = self._token

        if token is None:  # pragma: no cover - callers fetch a token first
            raise exc.OBFError("No access token available")

        request.headers["Authorization"] = f"Bearer {token.value.get_secret_value()}"

        return token

    def sync_auth_flow(
        self, request: httpx.Request
    ) -> Generator[httpx.Request, httpx.Response, None]:
        with self._sync_lock:
            if self._needs_token():
                token_response = yield self._token_request()
                token_response.read()

                self._store_token(token_response)

            used = self._authorize(request)

        response = yield request

        if response.status_code != 401:
            return

        # Token revoked or expired early: renew it once and retry.
        with self._sync_lock:
            if self._needs_token(used):
                token_response = yield self._token_request()
                token_response.read()

                self._store_token(token_response)

            self._authorize(request)

        yield request

    async def async_auth_flow(
        self,
        request: httpx.Request,
    ) -> AsyncGenerator[httpx.Request, httpx.Response]:
        async with self._async_lock:
            if self._needs_token():
                token_response = yield self._token_request()
                await token_response.aread()

                self._store_token(token_response)

            used = self._authorize(request)

        response = yield request

        if response.status_code != 401:
            return

        async with self._async_lock:
            if self._needs_token(used):
                token_response = yield self._token_request()
                await token_response.aread()

                self._store_token(token_response)

            self._authorize(request)

        yield request
