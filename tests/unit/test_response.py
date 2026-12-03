from __future__ import annotations

from datetime import datetime, timezone

import httpx
import pytest

from openbadgefactory import exceptions as exc
from openbadgefactory import models
from openbadgefactory._response import decode_body, parse_model, raise_for_status, retry_after

ERROR_BODY = {
    "timestamp": "2026-12-01T10:00:00Z",
    "status": 404,
    "error": "Not Found",
    "message": "Badge not found",
    "path": "/v2/badge/ORG/B1",
}


def test_decode_json() -> None:
    assert decode_body(httpx.Response(200, json={"a": 1})) == {"a": 1}


def test_decode_text() -> None:
    assert decode_body(httpx.Response(200, text="plain text")) == "plain text"


def test_decode_empty() -> None:
    assert decode_body(httpx.Response(204)) is None


@pytest.mark.parametrize("status", [200, 201, 204])
def test_success_does_not_raise(status: int) -> None:
    raise_for_status(httpx.Response(status))


@pytest.mark.parametrize(
    ("status", "error_cls"),
    [
        (400, exc.BadRequestError),
        (401, exc.AuthenticationError),
        (403, exc.PermissionDeniedError),
        (404, exc.NotFoundError),
        (409, exc.BadRequestError),
        (422, exc.BadRequestError),
        (429, exc.RateLimitError),
        (500, exc.ServerError),
        (503, exc.ServerError),
        (418, exc.APIError),
        (302, exc.APIError),
    ],
)
def test_status_mapping(status: int, error_cls: type[exc.APIError]) -> None:
    with pytest.raises(error_cls) as info:
        raise_for_status(httpx.Response(status))

    assert type(info.value) is error_cls
    assert info.value.status_code == status


def test_error_result_body_is_used() -> None:
    with pytest.raises(exc.NotFoundError) as info:
        raise_for_status(httpx.Response(404, json=ERROR_BODY))

    error = info.value

    assert str(error) == "[404] Badge not found"
    assert error.error == "Not Found"
    assert error.path == "/v2/badge/ORG/B1"
    assert error.body == ERROR_BODY


def test_error_name_when_message_is_empty() -> None:
    body = {"error": "Forbidden", "message": ""}

    with pytest.raises(exc.PermissionDeniedError, match=r"\[403\] Forbidden"):
        raise_for_status(httpx.Response(403, json=body))


def test_text_body_is_truncated() -> None:
    with pytest.raises(exc.ServerError) as info:
        raise_for_status(httpx.Response(502, text="x" * 1000))

    assert info.value.message == "x" * 200
    assert info.value.body == "x" * 1000


def test_reason_phrase_without_body() -> None:
    with pytest.raises(exc.ServerError, match=r"\[503\] Service Unavailable"):
        raise_for_status(httpx.Response(503))


def test_fallback_message_for_unknown_status() -> None:
    with pytest.raises(exc.ServerError, match=r"\[599\] HTTP error"):
        raise_for_status(httpx.Response(599))


def test_non_string_fields_are_ignored() -> None:
    with pytest.raises(exc.BadRequestError) as info:
        raise_for_status(httpx.Response(400, json={"message": 42, "error": None, "path": []}))

    assert info.value.message == "Bad Request"
    assert (info.value.error, info.value.path) == (None, None)


def test_rate_limit_carries_retry_after() -> None:
    response = httpx.Response(429, headers={"Retry-After": "12"})

    with pytest.raises(exc.RateLimitError) as info:
        raise_for_status(response)

    assert info.value.retry_after == 12.0


NOW = datetime(2026, 12, 1, 10, 0, 0, tzinfo=timezone.utc)


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        (None, None),
        ("5", 5.0),
        (" 1.5 ", 1.5),
        ("-3", 0.0),
        ("Tue, 01 Dec 2026 10:00:30 GMT", 30.0),
        ("Tue, 01 Dec 2026 09:59:00 GMT", 0.0),  # already in the past
        ("Tuesday, 01-Dec-26 10:00:30 GMT", 30.0),  # obsolete RFC 850 format
        ("Tue, 01 Dec 2026 10:00:30 -0000", 30.0),  # parsed without a time zone
        ("soon", None),
        ("", None),
    ],
)
def test_retry_after(header: str | None, expected: float | None) -> None:
    headers = {} if header is None else {"Retry-After": header}

    assert retry_after(httpx.Response(429, headers=headers), now=NOW) == expected


def test_retry_after_date_without_now_uses_current_time() -> None:
    response = httpx.Response(429, headers={"Retry-After": "Thu, 01 Jan 1970 00:00:00 GMT"})

    assert retry_after(response) == 0.0


def test_parse_model() -> None:
    badge = parse_model({"id": "B1", "name": "Python"}, models.BadgeSummary)

    assert isinstance(badge, models.BadgeSummary)
    assert badge.name == "Python"


def test_parse_generic_page() -> None:
    page = parse_model(
        {"result": [{"id": "B1"}, {"id": "B2"}], "total": 2}, models.Page[models.BadgeSummary]
    )

    assert [b.id for b in page.items] == ["B1", "B2"]
    assert all(isinstance(b, models.BadgeSummary) for b in page.items)


def test_parse_operation_result() -> None:
    result = parse_model({"success": True, "resource_id": "E1"}, models.OperationResult)

    assert result.resource_id == "E1"


def test_invalid_body_raises_response_validation_error() -> None:
    body = {"result": [{"id": "not valid"}]}

    with pytest.raises(exc.ResponseValidationError) as info:
        parse_model(body, models.Page[models.BadgeSummary])

    error = info.value

    assert error.body == body
    assert "result.0.id" in error.message
    assert isinstance(error.__cause__, Exception)
    assert type(error.__cause__).__name__ == "ValidationError"


def test_non_json_body_raises_response_validation_error() -> None:
    with pytest.raises(exc.ResponseValidationError, match="<root>"):
        parse_model("<html>oops</html>", models.OperationResult)
