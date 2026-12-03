"""Tests of the OAuth2 flow on its own, with plain httpx clients (no OBF Client)."""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING
from urllib.parse import parse_qs

import httpx
import pytest
import respx
from pydantic import SecretStr

from openbadgefactory import exceptions as exc
from openbadgefactory._auth import TOKEN_PATH, ClientCredentialsAuth

if TYPE_CHECKING:
    from collections.abc import Iterator

BASE_URL = "https://obf.test"
TOKEN_URL = f"{BASE_URL}{TOKEN_PATH}"


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def token(value: str = "tok-1", expires_in: int | None = 18000) -> httpx.Response:
    body: dict[str, object] = {"access_token": value, "token_type": "bearer"}

    if expires_in is not None:
        body["expires_in"] = expires_in

    return httpx.Response(200, json=body)


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def auth(clock: FakeClock) -> ClientCredentialsAuth:
    return ClientCredentialsAuth(
        "ORG123", SecretStr("s3cret"), TOKEN_URL, headers={"User-Agent": "test-agent"}, clock=clock
    )


@pytest.fixture
def api() -> Iterator[respx.MockRouter]:
    with respx.mock(base_url=BASE_URL, assert_all_called=False) as router:
        router.post(TOKEN_PATH, name="token").mock(return_value=token())
        router.get("/data", name="data").mock(return_value=httpx.Response(200))

        yield router


@pytest.fixture
def http(auth: ClientCredentialsAuth) -> Iterator[httpx.Client]:
    with httpx.Client(base_url=BASE_URL, auth=auth) as client:
        yield client


def test_credentials_only_in_form_body(http: httpx.Client, api: respx.MockRouter) -> None:
    http.get("/data")

    request = api["token"].calls.last.request

    assert parse_qs(request.content.decode()) == {
        "grant_type": ["client_credentials"],
        "client_id": ["ORG123"],
        "client_secret": ["s3cret"],
    }
    assert request.headers["Content-Type"] == "application/x-www-form-urlencoded"
    assert "Authorization" not in request.headers  # no HTTP basic
    assert request.headers["Accept"] == "application/json"
    assert request.headers["User-Agent"] == "test-agent"


def test_token_fetched_once_and_reused(http: httpx.Client, api: respx.MockRouter) -> None:
    http.get("/data")
    http.get("/data")

    assert api["token"].call_count == 1
    assert api["data"].call_count == 2
    assert api["data"].calls.last.request.headers["Authorization"] == "Bearer tok-1"


def test_token_renewed_before_expiry(
    http: httpx.Client, api: respx.MockRouter, clock: FakeClock
) -> None:
    api["token"].side_effect = [token("a", 600), token("b", 600)]

    http.get("/data")
    clock.now += 539  # renew at 600 - 60 s
    http.get("/data")

    assert api["token"].call_count == 1

    clock.now += 1
    http.get("/data")

    assert api["token"].call_count == 2
    assert api["data"].calls.last.request.headers["Authorization"] == "Bearer b"


def test_short_lived_token_uses_half_its_lifetime_as_margin(
    http: httpx.Client, api: respx.MockRouter, clock: FakeClock
) -> None:
    api["token"].side_effect = [token("a", 20), token("b", 20)]

    http.get("/data")
    clock.now += 9
    http.get("/data")

    assert api["token"].call_count == 1  # a 60 s margin would refetch on every call

    clock.now += 1
    http.get("/data")

    assert api["token"].call_count == 2


def test_missing_expires_in_uses_short_default(
    http: httpx.Client, api: respx.MockRouter, clock: FakeClock
) -> None:
    api["token"].side_effect = [token("a", None), token("b", None)]

    http.get("/data")
    clock.now += 539  # default 600 s lifetime, 60 s margin
    http.get("/data")

    assert api["token"].call_count == 1

    clock.now += 1
    http.get("/data")

    assert api["token"].call_count == 2


def test_invalidate_forces_a_new_token(
    http: httpx.Client, api: respx.MockRouter, auth: ClientCredentialsAuth
) -> None:
    http.get("/data")

    auth.invalidate()

    http.get("/data")

    assert api["token"].call_count == 2


def test_401_renews_token_once_and_retries(http: httpx.Client, api: respx.MockRouter) -> None:
    api["token"].side_effect = [token("old"), token("new")]
    api["data"].side_effect = [httpx.Response(401), httpx.Response(200)]

    response = http.get("/data")

    assert response.status_code == 200
    assert api["token"].call_count == 2
    assert api["data"].calls.last.request.headers["Authorization"] == "Bearer new"


def test_persistent_401_is_returned_to_the_caller(
    http: httpx.Client, api: respx.MockRouter
) -> None:
    api["token"].side_effect = [token("old"), token("new")]
    api["data"].mock(return_value=httpx.Response(401))

    response = http.get("/data")

    # The flow retries only once; turning the 401 into an exception is the client's job.
    assert response.status_code == 401
    assert api["data"].call_count == 2
    assert api["token"].call_count == 2


def test_401_with_token_already_replaced_does_not_refetch(
    auth: ClientCredentialsAuth, api: respx.MockRouter
) -> None:
    api["token"].mock(return_value=token("new"))

    # Drive the flow by hand: another request renews the token while this one
    # is waiting for its 401
    request = httpx.Request("GET", f"{BASE_URL}/data")
    flow = auth.sync_auth_flow(request)
    token_request = next(flow)
    response = httpx.Response(200, json={"access_token": "old"}, request=token_request)
    sent = flow.send(response)
    assert sent.headers["Authorization"] == "Bearer old"

    auth.invalidate()

    with httpx.Client(auth=auth) as other:
        api.get(f"{BASE_URL}/other").mock(return_value=httpx.Response(200))
        other.get(f"{BASE_URL}/other")  # fetches "new"

    retried = flow.send(httpx.Response(401, request=sent))

    assert retried.headers["Authorization"] == "Bearer new"
    assert api["token"].call_count == 1  # only the "new" one went through respx


@pytest.mark.parametrize("status", [400, 401, 403])
def test_rejected_credentials(http: httpx.Client, api: respx.MockRouter, status: int) -> None:
    api["token"].mock(return_value=httpx.Response(status, json={"error": "invalid_client"}))

    with pytest.raises(exc.AuthenticationError) as info:
        http.get("/data")

    assert info.value.status_code == status
    assert info.value.body == {"error": "invalid_client"}
    assert "client_id and client_secret" in info.value.message
    assert not api["data"].called


def test_token_endpoint_server_error(http: httpx.Client, api: respx.MockRouter) -> None:
    api["token"].mock(return_value=httpx.Response(503))

    with pytest.raises(exc.ServerError):
        http.get("/data")


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, json={"token_type": "bearer"}),
        httpx.Response(200, json={"access_token": ""}),
        httpx.Response(200, json={"access_token": "x", "expires_in": "soon"}),
        httpx.Response(200, text="<html>login</html>"),
    ],
)
def test_malformed_token_response(
    http: httpx.Client, api: respx.MockRouter, response: httpx.Response
) -> None:
    api["token"].mock(return_value=response)

    with pytest.raises(exc.ResponseValidationError):
        http.get("/data")


def test_failed_token_request_does_not_poison_the_cache(
    http: httpx.Client, api: respx.MockRouter
) -> None:
    api["token"].side_effect = [httpx.Response(503), token("ok")]

    with pytest.raises(exc.ServerError):
        http.get("/data")

    assert http.get("/data").status_code == 200


def test_concurrent_threads_share_one_token(http: httpx.Client, api: respx.MockRouter) -> None:
    with ThreadPoolExecutor(max_workers=8) as pool:
        statuses = list(pool.map(lambda _: http.get("/data").status_code, range(16)))

    assert statuses == [200] * 16
    assert api["token"].call_count == 1


async def test_async_flow(auth: ClientCredentialsAuth, api: respx.MockRouter) -> None:
    api["token"].side_effect = [token("old"), token("new")]
    api["data"].side_effect = [httpx.Response(200), httpx.Response(401), httpx.Response(200)]

    async with httpx.AsyncClient(base_url=BASE_URL, auth=auth) as client:
        assert (await client.get("/data")).status_code == 200
        assert (await client.get("/data")).status_code == 200  # 401 -> renewed -> retried

    assert api["token"].call_count == 2
    assert api["data"].calls.last.request.headers["Authorization"] == "Bearer new"


async def test_async_401_with_token_already_replaced_does_not_refetch(
    auth: ClientCredentialsAuth, api: respx.MockRouter
) -> None:
    api["token"].mock(return_value=token("new"))

    request = httpx.Request("GET", f"{BASE_URL}/data")
    flow = auth.async_auth_flow(request)
    token_request = await flow.__anext__()
    sent = await flow.asend(
        httpx.Response(200, json={"access_token": "old"}, request=token_request)
    )

    assert sent.headers["Authorization"] == "Bearer old"

    auth.invalidate()

    async with httpx.AsyncClient(auth=auth) as other:
        api.get(f"{BASE_URL}/other").mock(return_value=httpx.Response(200))
        await other.get(f"{BASE_URL}/other")  # fetches "new"

    retried = await flow.asend(httpx.Response(401, request=sent))

    assert retried.headers["Authorization"] == "Bearer new"
    assert api["token"].call_count == 1


async def test_concurrent_tasks_share_one_token(
    auth: ClientCredentialsAuth, api: respx.MockRouter
) -> None:
    async with httpx.AsyncClient(base_url=BASE_URL, auth=auth) as client:
        responses = await asyncio.gather(*(client.get("/data") for _ in range(16)))

    assert [r.status_code for r in responses] == [200] * 16
    assert api["token"].call_count == 1


async def test_async_rejected_credentials(
    auth: ClientCredentialsAuth, api: respx.MockRouter
) -> None:
    api["token"].mock(return_value=httpx.Response(401))

    async with httpx.AsyncClient(base_url=BASE_URL, auth=auth) as client:
        with pytest.raises(exc.AuthenticationError):
            await client.get("/data")


def test_secret_not_in_repr(auth: ClientCredentialsAuth, http: httpx.Client) -> None:
    with respx.mock(base_url=BASE_URL) as api:
        api.post(TOKEN_PATH).mock(return_value=token("tok-secret"))
        api.get("/data").mock(return_value=httpx.Response(200))
        http.get("/data")

    text = repr(auth) + repr(auth.__dict__)

    assert "s3cret" not in text
    assert "tok-secret" not in text
