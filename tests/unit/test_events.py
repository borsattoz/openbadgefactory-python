from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING, Any

import httpx
import pytest

from openbadgefactory import Client, models

if TYPE_CHECKING:
    import respx


BASE_URL = "https://obf.test"
EVENTS = "/v2/event/ORG123"
ISSUE = f"{EVENTS}/B1/issue"
OK = {"success": True, "resource_id": "E1"}
EVIDENCE = {"id": "https://example.com/work", "name": "Final project"}


def sent(route: respx.Route) -> Any:
    return json.loads(route.calls.last.request.content)


def params(route: respx.Route) -> dict[str, str]:
    return dict(route.calls.last.request.url.params)


def event_page(*ids: str, total: int | None = None) -> httpx.Response:
    body: dict[str, Any] = {"result": [{"id": i, "badge_id": "B1"} for i in ids]}

    if total is not None:
        body["total"] = total

    return httpx.Response(200, json=body)


def recipient(event_id: str = "E1", assertion_id: str = "A1") -> dict[str, Any]:
    return {"event_id": event_id, "assertion_id": assertion_id, "email": "a@example.com"}


@pytest.fixture
def no_sleep(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(Client, "_sleep", staticmethod(lambda _s: None))


def test_issue_minimal(client: Client, api: respx.MockRouter) -> None:
    route = api.post(ISSUE).mock(return_value=httpx.Response(200, json=OK))

    result = client.events.issue("B1", ["a@example.com", "b@example.com"])

    assert result.resource_id == "E1"
    assert sent(route) == {
        "recipient": [
            {"email": "a@example.com", "name": None},
            {"email": "b@example.com", "name": None},
        ],
        "api_consumer_id": None,  # required by the API: always sent, null by default
    }


def test_issue_uses_the_client_api_consumer_id(api: respx.MockRouter) -> None:
    route = api.post(ISSUE).mock(return_value=httpx.Response(200, json=OK))

    with Client("ORG123", "s3cret", base_url=BASE_URL, api_consumer_id="moodle-plugin") as obf:
        obf.events.issue("B1", ["a@example.com"])

        assert sent(route)["api_consumer_id"] == "moodle-plugin"

        obf.events.issue("B1", ["a@example.com"], api_consumer_id="bulk-import")

        assert sent(route)["api_consumer_id"] == "bulk-import"


def test_issue_all_options(client: Client, api: respx.MockRouter) -> None:
    route = api.post(ISSUE).mock(return_value=httpx.Response(200, json=OK))
    issued = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)

    client.events.issue(
        "B1",
        [
            models.IssueRecipient(email="a@example.com", name="Ada Lovelace", show_name=True),
            "b@example.com",
        ],
        event_name="Python course, December",
        issued_on=issued,
        expires_on=issued + timedelta(days=365),
        client_alias_id="ALIAS1",
        log_entry={"course_id": 123},
        criteria_add="Passed with honours",
        send_email=False,
        show_report=False,
        email_message=models.EmailMessage(subject="Congratulations!"),
    )

    body = sent(route)

    assert body["recipient"][0] == {
        "email": "a@example.com",
        "name": "Ada Lovelace",
        "show_name": True,
    }
    assert body["event_name"] == "Python course, December"
    assert body["issued_on"] == 1_796_119_200
    assert body["expires_on"] == 1_796_119_200 + 365 * 86_400
    assert body["client_alias_id"] == "ALIAS1"
    assert body["log_entry"] == {"course_id": 123}
    assert body["criteria_add"] == "Passed with honours"
    assert body["send_email"] is False  # False is sent, not dropped like None
    assert body["show_report"] is False
    assert body["email_message"] == {"subject": "Congratulations!"}


def test_issue_accepts_unix_timestamps(client: Client, api: respx.MockRouter) -> None:
    route = api.post(ISSUE).mock(return_value=httpx.Response(200, json=OK))

    client.events.issue("B1", ["a@example.com"], issued_on=1_700_000_000)

    assert sent(route)["issued_on"] == 1_700_000_000


@pytest.mark.parametrize(
    ("kwargs", "error", "match"),
    [
        ({"recipients": "a@example.com"}, TypeError, "not a string"),
        ({"recipients": []}, ValueError, "at least 1"),
        ({"recipients": ["not-an-email"]}, ValueError, "email"),
        ({"badge_id": "../B1"}, ValueError, "Invalid badge_id"),
        ({"client_alias_id": "bad alias"}, ValueError, "Invalid client_alias_id"),
        ({"issued_on": datetime(2026, 1, 1)}, ValueError, "timezone-aware"),
        ({"expires_on": -1}, ValueError, "expires_on must be >= 0"),
    ],
)
def test_issue_validates_before_sending(
    client: Client,
    api: respx.MockRouter,
    kwargs: dict[str, Any],
    error: type[Exception],
    match: str,
) -> None:
    arguments: dict[str, Any] = {"badge_id": "B1", "recipients": ["a@example.com"], **kwargs}

    with pytest.raises(error, match=match):
        client.events.issue(arguments.pop("badge_id"), arguments.pop("recipients"), **arguments)

    assert not api["token"].called  # nothing was sent
