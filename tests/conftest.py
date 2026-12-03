from __future__ import annotations

from typing import TYPE_CHECKING

import httpx
import pytest
import respx

from openbadgefactory import AsyncClient, Client

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator

BASE_URL = "https://obf.test"
CLIENT_ID = "ORG123"
TOKEN_URL = f"{BASE_URL}/v2/client/oauth2/token"


def token_response(token: str = "tok-1", expires_in: int = 3600) -> httpx.Response:  # noqa: S107
    return httpx.Response(
        200, json={"access_token": token, "token_type": "bearer", "expires_in": expires_in}
    )


@pytest.fixture
def client_id() -> str:
    return CLIENT_ID


@pytest.fixture(autouse=True)
def _no_env_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("OBF_CLIENT_ID", "OBF_CLIENT_SECRET", "OBF_BASE_URL"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def api() -> Iterator[respx.MockRouter]:
    with respx.mock(base_url=BASE_URL, assert_all_called=False) as router:
        router.post("/v2/client/oauth2/token", name="token").mock(return_value=token_response())

        yield router


@pytest.fixture
def client(api: respx.MockRouter, monkeypatch: pytest.MonkeyPatch) -> Iterator[Client]:
    monkeypatch.setattr(Client, "_sleep", staticmethod(lambda _s: None))
    with Client(CLIENT_ID, "s3cret", base_url=BASE_URL) as c:
        yield c


@pytest.fixture
async def aclient(
    api: respx.MockRouter, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[AsyncClient]:
    async def no_sleep(_s: float) -> None:
        return None

    monkeypatch.setattr(AsyncClient, "_sleep", staticmethod(no_sleep))
    async with AsyncClient(CLIENT_ID, "s3cret", base_url=BASE_URL) as c:
        yield c
