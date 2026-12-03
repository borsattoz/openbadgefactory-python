from __future__ import annotations

import pickle

import pytest

from openbadgefactory import exceptions as exc


@pytest.mark.parametrize("name", exc.__all__)
def test_every_error_derives_from_obf_error(name: str) -> None:
    assert issubclass(getattr(exc, name), exc.OBFError)


@pytest.mark.parametrize(
    "cls",
    [
        exc.BadRequestError,
        exc.AuthenticationError,
        exc.PermissionDeniedError,
        exc.NotFoundError,
        exc.RateLimitError,
        exc.ServerError,
    ],
)
def test_http_errors_are_api_errors(cls: type[exc.APIError]) -> None:
    assert issubclass(cls, exc.APIError)


def test_timeout_is_a_connection_error() -> None:
    assert issubclass(exc.APITimeoutError, exc.APIConnectionError)


def test_no_clash_with_builtin_or_pydantic_names() -> None:
    assert not hasattr(exc, "ConnectionError")
    assert not hasattr(exc, "ValidationError")


def test_api_error_attributes_and_str() -> None:
    body = {"status": 404, "error": "Not Found", "message": "No badge", "path": "/v2/badge/X/Y"}
    error = exc.NotFoundError(
        "No badge", status_code=404, body=body, error="Not Found", path="/v2/badge/X/Y"
    )

    assert str(error) == "[404] No badge"
    assert error.message == "No badge"
    assert error.status_code == 404
    assert error.body == body
    assert error.error == "Not Found"
    assert error.path == "/v2/badge/X/Y"


def test_api_error_optional_fields_default_to_none() -> None:
    error = exc.ServerError("boom", status_code=502)
    assert (error.body, error.error, error.path) == (None, None, None)


def test_rate_limit_retry_after() -> None:
    error = exc.RateLimitError("slow down", status_code=429, retry_after=7.0)

    assert error.retry_after == 7.0
    assert exc.RateLimitError("slow down", status_code=429).retry_after is None


def test_response_validation_error_keeps_body() -> None:
    error = exc.ResponseValidationError("bad response", body={"result": "nope"})

    assert str(error) == "bad response"
    assert error.body == {"result": "nope"}


@pytest.mark.parametrize(
    "error",
    [
        exc.OBFError("generic"),
        exc.APIConnectionError("refused"),
        exc.APITimeoutError("timed out"),
        exc.ResponseValidationError("bad", body=[1, 2]),
        exc.APIError("teapot", status_code=418, body="text"),
        exc.NotFoundError("missing", status_code=404, error="Not Found", path="/x"),
        exc.RateLimitError("slow", status_code=429, retry_after=3.0),
    ],
)
def test_errors_survive_pickling(error: exc.OBFError) -> None:
    restored = pickle.loads(pickle.dumps(error))  # noqa: S301 - data we just created

    assert type(restored) is type(error)
    assert restored.args == error.args
    assert restored.__dict__ == error.__dict__
    assert str(restored) == str(error)
