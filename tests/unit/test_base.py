from __future__ import annotations

import pytest
from pydantic import SecretStr

from openbadgefactory import exceptions as exc
from openbadgefactory._base import (
    DEFAULT_BASE_URL,
    DEFAULT_MAX_RETRIES,
    DEFAULT_MAX_RETRY_AFTER,
    DEFAULT_TIMEOUT,
    USER_AGENT,
    RequestSpec,
    RetryPolicy,
    Settings,
)
from openbadgefactory._spec import API_SPEC_VERSION
from openbadgefactory._version import __version__

ID = "ORG123"
SECRET = "s3cret"


def test_explicit_arguments() -> None:
    settings = Settings.resolve(
        client_id=ID,
        client_secret=SECRET,
        base_url="https://obf.test/",
        timeout=5,
        max_retries=1,
        max_retry_after=30,
    )

    assert settings.client_id == "ORG123"
    assert settings.client_secret.get_secret_value() == "s3cret"
    assert settings.base_url == "https://obf.test"
    assert settings.timeout == 5
    assert settings.retry.max_retries == 1
    assert settings.retry.max_retry_after == 30


def test_defaults() -> None:
    settings = Settings.resolve(client_id=ID, client_secret=SECRET)

    assert settings.base_url == DEFAULT_BASE_URL
    assert settings.timeout == DEFAULT_TIMEOUT
    assert settings.retry.max_retries == DEFAULT_MAX_RETRIES
    assert settings.retry.max_retry_after == DEFAULT_MAX_RETRY_AFTER
    assert settings.user_agent == USER_AGENT


def test_resolve_ignores_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OBF_BASE_URL", "https://evil.test")

    settings = Settings.resolve(client_id=ID, client_secret=SECRET)

    assert settings.base_url == DEFAULT_BASE_URL  # credentials never go to $OBF_BASE_URL


def test_secret_str_is_accepted() -> None:
    settings = Settings.resolve(client_id="ORG", client_secret=SecretStr("x"))

    assert settings.client_secret.get_secret_value() == "x"


@pytest.mark.parametrize(
    ("client_id", "client_secret"), [("", "x"), ("ORG", ""), ("ORG", SecretStr(""))]
)
def test_missing_credentials(client_id: str, client_secret: str | SecretStr) -> None:
    with pytest.raises(exc.OBFError, match="Missing credentials"):
        Settings.resolve(client_id=client_id, client_secret=client_secret)


@pytest.mark.parametrize("client_id", ["ORG 1", "ORG/1", "../x", "a" * 101, "ÖRG"])
def test_invalid_client_id(client_id: str) -> None:
    with pytest.raises(exc.OBFError, match="Invalid client_id"):
        Settings.resolve(client_id=client_id, client_secret="x")


@pytest.mark.parametrize(
    "base_url",
    ["openbadgefactory.com", "ftp://obf.test", "https://", "https://obf.test?x=1", "/v2"],
)
def test_invalid_base_url(base_url: str) -> None:
    with pytest.raises(ValueError, match="base_url"):
        Settings.resolve(client_id=ID, client_secret=SECRET, base_url=base_url)


@pytest.mark.parametrize("timeout", [0, -1])
def test_invalid_timeout(timeout: float) -> None:
    with pytest.raises(ValueError, match="timeout"):
        Settings.resolve(client_id=ID, client_secret=SECRET, timeout=timeout)


def test_negative_retries() -> None:
    with pytest.raises(ValueError, match="max_retries"):
        Settings.resolve(client_id=ID, client_secret=SECRET, max_retries=-1)


def test_negative_max_retry_after() -> None:
    with pytest.raises(ValueError, match="max_retry_after"):
        Settings.resolve(client_id=ID, client_secret=SECRET, max_retry_after=-1)


def test_secret_not_in_repr() -> None:
    settings = Settings.resolve(client_id=ID, client_secret=SECRET)

    assert "s3cret" not in repr(settings)
    assert "s3cret" not in repr(settings.make_auth())


def test_from_env_reads_all_variables() -> None:
    env = {
        "OBF_CLIENT_ID": "ENVORG",
        "OBF_CLIENT_SECRET": "env-secret",
        "OBF_BASE_URL": "https://factory.cancred.ca/",
    }
    settings = Settings.from_env(env, timeout=5)

    assert settings.client_id == "ENVORG"
    assert settings.client_secret.get_secret_value() == "env-secret"
    assert settings.base_url == "https://factory.cancred.ca"
    assert settings.timeout == 5


def test_from_env_default_base_url() -> None:
    settings = Settings.from_env({"OBF_CLIENT_ID": "ENVORG", "OBF_CLIENT_SECRET": "x"})

    assert settings.base_url == DEFAULT_BASE_URL


def test_from_env_explicit_base_url_wins() -> None:
    env = {"OBF_CLIENT_ID": "ENVORG", "OBF_CLIENT_SECRET": "x", "OBF_BASE_URL": "https://a.test"}

    assert Settings.from_env(env, base_url="https://b.test").base_url == "https://b.test"


def test_from_env_reads_os_environ_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OBF_CLIENT_ID", "OSORG")
    monkeypatch.setenv("OBF_CLIENT_SECRET", "os-secret")
    monkeypatch.delenv("OBF_BASE_URL", raising=False)

    assert Settings.from_env().client_id == "OSORG"


@pytest.mark.parametrize(
    ("env", "missing"),
    [
        ({}, "OBF_CLIENT_ID, OBF_CLIENT_SECRET"),
        ({"OBF_CLIENT_ID": "ORG"}, "OBF_CLIENT_SECRET"),
        ({"OBF_CLIENT_ID": "", "OBF_CLIENT_SECRET": "x"}, "OBF_CLIENT_ID"),
    ],
)
def test_from_env_missing_variables(env: dict[str, str], missing: str) -> None:
    with pytest.raises(exc.OBFError, match=f"Missing environment variables: {missing}$"):
        Settings.from_env(env)


def test_user_agent_contains_version() -> None:
    expected = f"openbadgefactory-python/{__version__} (obf-api-spec/{API_SPEC_VERSION})"

    assert expected == USER_AGENT


def test_custom_user_agent_is_appended() -> None:
    settings = Settings.resolve(
        client_id=ID, client_secret=SECRET, user_agent=" moodle-plugin/2.1 "
    )

    assert settings.user_agent == f"{USER_AGENT} moodle-plugin/2.1"
    assert settings.headers == {"Accept": "application/json", "User-Agent": settings.user_agent}


def test_urls() -> None:
    settings = Settings.resolve(client_id=ID, client_secret=SECRET, base_url="https://obf.test/")

    assert settings.token_url == "https://obf.test/v2/client/oauth2/token"
    assert settings.url("/v2/badge/ORG123") == "https://obf.test/v2/badge/ORG123"

    with pytest.raises(ValueError, match="must start with"):
        settings.url("v2/badge")


def test_make_auth_sends_user_agent_to_token_endpoint() -> None:
    settings = Settings.resolve(client_id=ID, client_secret=SECRET, user_agent="app/1")
    request = settings.make_auth()._token_request()

    assert str(request.url) == settings.token_url
    assert request.headers["User-Agent"] == settings.user_agent


CONNECTION = exc.APIConnectionError("refused")
TIMEOUT = exc.APITimeoutError("timed out")
SERVER = exc.ServerError("boom", status_code=503)
RATE_LIMIT = exc.RateLimitError("slow", status_code=429)
NOT_FOUND = exc.NotFoundError("missing", status_code=404)
BAD_RESPONSE = exc.ResponseValidationError("bad")


@pytest.mark.parametrize(
    ("error", "method", "sent", "expected"),
    [
        # never reached the API: safe for any method
        (CONNECTION, "POST", False, True),
        (SERVER, "POST", False, True),  # e.g. 5xx from the token endpoint
        # reached the API: only idempotent methods...
        (CONNECTION, "GET", True, True),
        (TIMEOUT, "PUT", True, True),
        (SERVER, "delete", True, True),
        (TIMEOUT, "POST", True, False),
        (SERVER, "POST", True, False),
        # ...except 429, which the API did not process
        (RATE_LIMIT, "POST", True, True),
        # errors that a retry cannot fix
        (NOT_FOUND, "GET", True, False),
        (BAD_RESPONSE, "GET", True, False),
        (exc.AuthenticationError("no", status_code=401), "GET", False, False),
    ],
)
def test_should_retry(error: exc.OBFError, method: str, sent: bool, expected: bool) -> None:
    policy = RetryPolicy(max_retries=2)

    assert policy.should_retry(error, method=method, attempt=0, request_sent=sent) is expected


def test_retries_are_bounded() -> None:
    policy = RetryPolicy(max_retries=2)

    assert policy.should_retry(SERVER, method="GET", attempt=1, request_sent=True)
    assert not policy.should_retry(SERVER, method="GET", attempt=2, request_sent=True)

    no_retries = RetryPolicy(max_retries=0)

    assert not no_retries.should_retry(RATE_LIMIT, method="GET", attempt=0, request_sent=True)


def test_backoff_without_jitter() -> None:
    policy = RetryPolicy(jitter=lambda: 0.0)

    assert [policy.delay(n) for n in range(6)] == [0.5, 1.0, 2.0, 4.0, 8.0, 8.0]


def test_jitter_adds_up_to_one_extra_backoff() -> None:
    assert RetryPolicy(jitter=lambda: 0.5).delay(1) == 1.5
    assert RetryPolicy(jitter=lambda: 1.0).delay(3) == 8.0  # 8.0, capped


def test_default_jitter_stays_in_range() -> None:
    policy = RetryPolicy()

    assert all(0.5 <= policy.delay(0) <= 1.0 for _ in range(100))


def test_retry_after_is_honoured_exactly() -> None:
    policy = RetryPolicy(jitter=lambda: 0.9)

    assert policy.delay(0, retry_after=3.0) == 3.0
    assert policy.delay(0, retry_after=0.0) == 0.0
    assert policy.delay(0, retry_after=30.0) == 30.0  # not cut to max_backoff
    assert policy.delay(0, retry_after=-1.0) == 0.0


@pytest.mark.parametrize(
    ("retry_after", "expected"),
    [(None, True), (0.0, True), (60.0, True), (60.5, False), (3600.0, False)],
)
def test_long_retry_after_is_raised_not_waited(retry_after: float | None, expected: bool) -> None:
    error = exc.RateLimitError("slow", status_code=429, retry_after=retry_after)
    policy = RetryPolicy(max_retry_after=60.0)

    assert policy.should_retry(error, method="GET", attempt=0, request_sent=True) is expected


def test_negative_max_retries_rejected() -> None:
    with pytest.raises(ValueError, match="max_retries"):
        RetryPolicy(max_retries=-1)


def test_request_spec() -> None:
    spec = RequestSpec("GET", "/v2/x", parse=lambda body: len(body), params={"limit": 10})

    assert spec.parse([1, 2, 3]) == 3
    assert spec.json is None

    with pytest.raises(AttributeError):
        spec.method = "POST"  # type: ignore[misc]


def test_idempotent_overrides_the_method() -> None:
    policy = RetryPolicy(max_retries=2)
    server = exc.ServerError("boom", status_code=503)

    # a PUT that appends is not safe to resend...
    assert not policy.should_retry(
        server, method="PUT", attempt=0, request_sent=True, idempotent=False
    )
    # ...a POST declared idempotent is
    assert policy.should_retry(server, method="POST", attempt=0, request_sent=True, idempotent=True)

    # if it never reached the API, it is always safe
    assert policy.should_retry(
        server, method="PUT", attempt=0, request_sent=False, idempotent=False
    )


def test_request_spec_idempotency() -> None:
    assert RequestSpec("GET", "/x", parse=str).is_idempotent
    assert RequestSpec("put", "/x", parse=str).is_idempotent
    assert not RequestSpec("POST", "/x", parse=str).is_idempotent
    assert not RequestSpec("PUT", "/x", parse=str, idempotent=False).is_idempotent


def test_api_consumer_id() -> None:
    assert Settings.resolve(client_id=ID, client_secret=SECRET).api_consumer_id is None

    settings = Settings.resolve(client_id=ID, client_secret=SECRET, api_consumer_id=" app ")

    assert settings.api_consumer_id == "app"

    env = {"OBF_CLIENT_ID": "ORG", "OBF_CLIENT_SECRET": "x"}

    assert Settings.from_env(env, api_consumer_id="app").api_consumer_id == "app"

    with pytest.raises(ValueError, match="api_consumer_id"):
        Settings.resolve(client_id=ID, client_secret=SECRET, api_consumer_id="  ")
