from __future__ import annotations

import json
from typing import TYPE_CHECKING

import httpx
import pytest

from openbadgefactory import AsyncClient, Client
from openbadgefactory import exceptions as exc
from openbadgefactory._base import USER_AGENT, RawBody, RequestSpec

if TYPE_CHECKING:
    import respx

BASE_URL = "https://obf.test"
PING = "/v2/client/ORG123/ping"
ISSUE = "/v2/event/ORG123/B1/issue"


def post_spec() -> RequestSpec[object]:
    """A non-idempotent call, as issuing a badge will be."""
    return RequestSpec("POST", ISSUE, parse=lambda body: body, json={"recipient": []})


def get_spec() -> RequestSpec[object]:
    return RequestSpec("GET", "/v2/badge/ORG123", parse=lambda body: body)


@pytest.fixture
def sleeps(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Record the delays the clients would sleep, without sleeping."""
    recorded: list[float] = []

    async def async_sleep(seconds: float) -> None:
        recorded.append(seconds)

    monkeypatch.setattr(Client, "_sleep", staticmethod(recorded.append))
    monkeypatch.setattr(AsyncClient, "_sleep", staticmethod(async_sleep))

    return recorded


def test_repr_hides_the_secret() -> None:
    with Client("ORG123", "s3cret", base_url=BASE_URL) as client:
        assert repr(client) == "Client(client_id='ORG123', base_url='https://obf.test')"
        assert "s3cret" not in repr(client.__dict__)


def test_constructor_ignores_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OBF_BASE_URL", "https://evil.test")

    with Client("ORG123", "s3cret") as client:
        assert client.base_url == "https://openbadgefactory.com"


def test_invalid_arguments_fail_early() -> None:
    with pytest.raises(exc.OBFError, match="Invalid client_id"):
        Client("not valid", "s3cret")


def test_from_env() -> None:
    env = {
        "OBF_CLIENT_ID": "ENVORG",
        "OBF_CLIENT_SECRET": "x",
        "OBF_BASE_URL": "https://factory.cancred.ca",
    }

    with Client.from_env(env, timeout=5) as client:
        assert isinstance(client, Client)
        assert client.client_id == "ENVORG"
        assert client.base_url == "https://factory.cancred.ca"


def test_from_env_missing_variables() -> None:
    with pytest.raises(exc.OBFError, match="OBF_CLIENT_SECRET"):
        Client.from_env({"OBF_CLIENT_ID": "ORG"})


def test_own_http_client_is_closed() -> None:
    client = Client("ORG123", "s3cret")
    client.close()

    assert client._http.is_closed


def test_injected_http_client_is_not_closed() -> None:
    http = httpx.Client()

    with Client("ORG123", "s3cret", http_client=http):
        pass

    assert not http.is_closed

    http.close()


def test_ping(client: Client, api: respx.MockRouter) -> None:
    route = api.get(PING).mock(return_value=httpx.Response(200, json={"success": True}))

    assert client.ping() is True

    request = route.calls.last.request

    assert request.headers["Authorization"] == "Bearer tok-1"
    assert request.headers["Accept"] == "application/json"
    assert request.headers["User-Agent"] == USER_AGENT


def test_ping_accepts_an_empty_200(client: Client, api: respx.MockRouter) -> None:
    api.get(PING).mock(return_value=httpx.Response(200))

    assert client.ping() is True


def test_ping_reports_unsuccessful_answer(client: Client, api: respx.MockRouter) -> None:
    api.get(PING).mock(return_value=httpx.Response(200, json={"success": False}))

    assert client.ping() is False


def test_token_is_shared_across_requests(client: Client, api: respx.MockRouter) -> None:
    route = api.get(PING).mock(return_value=httpx.Response(200, json={"success": True}))

    client.ping()
    client.ping()

    assert api["token"].call_count == 1
    assert route.call_count == 2


def test_custom_user_agent_and_timeout(api: respx.MockRouter) -> None:
    route = api.get(PING).mock(return_value=httpx.Response(200, json={}))

    with Client("ORG123", "s3cret", base_url=BASE_URL, timeout=5, user_agent="app/1") as client:
        client.ping()

    request = route.calls.last.request

    assert request.headers["User-Agent"] == f"{USER_AGENT} app/1"
    assert request.extensions["timeout"] == {"connect": 5, "read": 5, "write": 5, "pool": 5}
    assert api["token"].calls.last.request.headers["User-Agent"] == f"{USER_AGENT} app/1"


def test_params_and_json_body(client: Client, api: respx.MockRouter) -> None:
    get_route = api.get("/v2/badge/ORG123").mock(return_value=httpx.Response(200, json={}))
    post_route = api.post(ISSUE).mock(return_value=httpx.Response(200, json={}))

    client._execute(RequestSpec("GET", "/v2/badge/ORG123", parse=lambda b: b, params={"limit": 10}))
    client._execute(post_spec())

    assert get_route.calls.last.request.url.params["limit"] == "10"
    assert json.loads(post_route.calls.last.request.content) == {"recipient": []}


def test_raw_body_and_custom_accept(client: Client, api: respx.MockRouter) -> None:
    route = api.get("/v2/x").mock(
        return_value=httpx.Response(200, content=b"\x00\xff", headers={"Content-Type": "a/b"})
    )
    spec = RequestSpec("GET", "/v2/x", parse=lambda body: body, accept="a/b", raw=True)

    body = client._execute(spec)

    assert body == RawBody(b"\x00\xff", "a/b")
    assert route.calls.last.request.headers["Accept"] == "a/b"


def test_http_errors_become_api_errors(client: Client, api: respx.MockRouter) -> None:
    api.get(PING).mock(return_value=httpx.Response(404, json={"message": "Nope"}))

    with pytest.raises(exc.NotFoundError, match="Nope"):
        client.ping()


def test_persistent_401_raises_authentication_error(client: Client, api: respx.MockRouter) -> None:
    api.get(PING).mock(return_value=httpx.Response(401))

    with pytest.raises(exc.AuthenticationError):
        client.ping()

    assert api["token"].call_count == 2  # renewed once by the auth flow


def test_invalid_body_raises_response_validation_error(
    client: Client, api: respx.MockRouter, sleeps: list[float]
) -> None:
    route = api.get(PING).mock(return_value=httpx.Response(200, json={"success": "maybe"}))

    with pytest.raises(exc.ResponseValidationError):
        client.ping()

    assert route.call_count == 1
    assert sleeps == []


def test_get_is_retried_on_5xx(client: Client, api: respx.MockRouter, sleeps: list[float]) -> None:
    route = api.get(PING).mock(
        side_effect=[httpx.Response(503), httpx.Response(502), httpx.Response(200, json={})]
    )

    assert client.ping() is True
    assert route.call_count == 3
    # exponential backoff with jitter: 0.5 s then 1 s, each plus up to 100%
    assert len(sleeps) == 2
    assert 0.5 <= sleeps[0] <= 1.0
    assert 1.0 <= sleeps[1] <= 2.0


def test_retries_are_bounded(client: Client, api: respx.MockRouter, sleeps: list[float]) -> None:
    route = api.get(PING).mock(return_value=httpx.Response(500))

    with pytest.raises(exc.ServerError):
        client.ping()

    assert route.call_count == 3  # 1 attempt + 2 retries
    assert len(sleeps) == 2


def test_max_retries_zero(api: respx.MockRouter, sleeps: list[float]) -> None:
    route = api.get(PING).mock(return_value=httpx.Response(500))

    with (
        Client("ORG123", "s3cret", base_url=BASE_URL, max_retries=0) as client,
        pytest.raises(exc.ServerError),
    ):
        client.ping()

    assert route.call_count == 1


def test_post_is_not_retried_on_5xx(
    client: Client, api: respx.MockRouter, sleeps: list[float]
) -> None:
    route = api.post(ISSUE).mock(return_value=httpx.Response(500))

    with pytest.raises(exc.ServerError):
        client._execute(post_spec())

    assert route.call_count == 1
    assert sleeps == []


def test_post_is_retried_on_429_after_retry_after(
    client: Client, api: respx.MockRouter, sleeps: list[float]
) -> None:
    route = api.post(ISSUE).mock(
        side_effect=[
            httpx.Response(429, headers={"Retry-After": "30"}),
            httpx.Response(200, json={"success": True}),
        ]
    )

    assert client._execute(post_spec()) == {"success": True}
    assert route.call_count == 2
    assert sleeps == [30.0]  # honoured exactly, not cut to max_backoff


def test_long_retry_after_is_raised_at_once(
    client: Client, api: respx.MockRouter, sleeps: list[float]
) -> None:
    route = api.get(PING).mock(return_value=httpx.Response(429, headers={"Retry-After": "3600"}))

    with pytest.raises(exc.RateLimitError) as info:
        client.ping()

    assert info.value.retry_after == 3600.0
    assert route.call_count == 1
    assert sleeps == []


def test_max_retry_after_is_configurable(api: respx.MockRouter, sleeps: list[float]) -> None:
    api.get(PING).mock(
        side_effect=[
            httpx.Response(429, headers={"Retry-After": "300"}),
            httpx.Response(200, json={}),
        ]
    )

    with Client("ORG123", "s3cret", base_url=BASE_URL, max_retry_after=600) as client:
        assert client.ping() is True

    assert sleeps == [300.0]


def test_connect_error_is_retried_even_for_post(
    client: Client, api: respx.MockRouter, sleeps: list[float]
) -> None:
    route = api.post(ISSUE).mock(
        side_effect=[httpx.ConnectError("refused"), httpx.Response(200, json={})]
    )

    client._execute(post_spec())

    assert route.call_count == 2


def test_read_timeout_on_post_is_not_retried(
    client: Client, api: respx.MockRouter, sleeps: list[float]
) -> None:
    route = api.post(ISSUE).mock(side_effect=httpx.ReadTimeout("slow"))

    with pytest.raises(exc.APITimeoutError) as info:
        client._execute(post_spec())

    assert route.call_count == 1  # the badge may have been issued: never resend
    assert isinstance(info.value.__cause__, httpx.ReadTimeout)


def test_read_timeout_on_get_is_retried(
    client: Client, api: respx.MockRouter, sleeps: list[float]
) -> None:
    route = api.get("/v2/badge/ORG123").mock(
        side_effect=[httpx.ReadTimeout("slow"), httpx.Response(200, json={})]
    )

    client._execute(get_spec())

    assert route.call_count == 2


def test_transport_errors_never_leak(
    client: Client, api: respx.MockRouter, sleeps: list[float]
) -> None:
    api.get(PING).mock(side_effect=httpx.RemoteProtocolError("bad framing"))

    with pytest.raises(exc.APIConnectionError) as info:
        client.ping()

    assert not isinstance(info.value, exc.APITimeoutError)
    assert isinstance(info.value.__cause__, httpx.RemoteProtocolError)


def test_token_failure_is_retried_even_for_post(
    client: Client, api: respx.MockRouter, sleeps: list[float]
) -> None:
    api["token"].side_effect = [
        httpx.Response(503),
        httpx.Response(200, json={"access_token": "tok-2", "expires_in": 3600}),
    ]

    route = api.post(ISSUE).mock(return_value=httpx.Response(200, json={}))

    client._execute(post_spec())

    assert route.call_count == 1  # the POST itself was sent exactly once
    assert route.calls.last.request.headers["Authorization"] == "Bearer tok-2"


def test_rejected_credentials_are_not_retried(
    client: Client, api: respx.MockRouter, sleeps: list[float]
) -> None:
    api["token"].mock(return_value=httpx.Response(401))

    with pytest.raises(exc.AuthenticationError):
        client.ping()

    assert api["token"].call_count == 1
    assert sleeps == []


async def test_async_ping(aclient: AsyncClient, api: respx.MockRouter) -> None:
    route = api.get(PING).mock(return_value=httpx.Response(200, json={"success": True}))

    assert await aclient.ping() is True
    assert route.calls.last.request.headers["Authorization"] == "Bearer tok-1"


async def test_async_retries(
    aclient: AsyncClient, api: respx.MockRouter, sleeps: list[float]
) -> None:
    get_route = api.get(PING).mock(side_effect=[httpx.Response(503), httpx.Response(200, json={})])
    post_route = api.post(ISSUE).mock(return_value=httpx.Response(500))

    assert await aclient.ping() is True

    with pytest.raises(exc.ServerError):
        await aclient._execute(post_spec())

    assert get_route.call_count == 2
    assert post_route.call_count == 1
    assert len(sleeps) == 1


async def test_async_transport_errors(
    aclient: AsyncClient, api: respx.MockRouter, sleeps: list[float]
) -> None:
    api.post(ISSUE).mock(side_effect=httpx.ReadTimeout("slow"))
    api.get(PING).mock(side_effect=httpx.ConnectError("refused"))

    with pytest.raises(exc.APITimeoutError):
        await aclient._execute(post_spec())

    with pytest.raises(exc.APIConnectionError):
        await aclient.ping()

    assert len(sleeps) == 2  # only the GET was retried


async def test_async_token_failure_is_retried(
    aclient: AsyncClient, api: respx.MockRouter, sleeps: list[float]
) -> None:
    api["token"].side_effect = [
        httpx.Response(503),
        httpx.Response(200, json={"access_token": "tok-2", "expires_in": 3600}),
    ]

    route = api.post(ISSUE).mock(return_value=httpx.Response(200, json={}))

    await aclient._execute(post_spec())

    assert route.call_count == 1


async def test_async_from_env_and_injected_client() -> None:
    http = httpx.AsyncClient()
    env = {"OBF_CLIENT_ID": "ENVORG", "OBF_CLIENT_SECRET": "x"}

    async with AsyncClient.from_env(env, http_client=http) as client:
        assert isinstance(client, AsyncClient)
        assert client.client_id == "ENVORG"

    assert not http.is_closed
    await http.aclose()


async def test_async_own_http_client_is_closed() -> None:
    client = AsyncClient("ORG123", "s3cret")

    await client.aclose()

    assert client._http.is_closed


def test_real_sleep_functions() -> None:
    Client._sleep(0.0)


async def test_real_async_sleep_function() -> None:
    await AsyncClient._sleep(0.0)


def test_api_consumer_id_property() -> None:
    with Client("ORG123", "s3cret", api_consumer_id="app") as client:
        assert client.api_consumer_id == "app"

    with Client.from_env({"OBF_CLIENT_ID": "ORG", "OBF_CLIENT_SECRET": "x"}) as client:
        assert client.api_consumer_id is None


def test_spec_idempotency_is_honoured(
    client: Client, api: respx.MockRouter, sleeps: list[float]
) -> None:
    route = api.put("/v2/x").mock(return_value=httpx.Response(503))
    spec = RequestSpec("PUT", "/v2/x", parse=lambda body: body, idempotent=False)

    with pytest.raises(exc.ServerError):
        client._execute(spec)

    assert route.call_count == 1
