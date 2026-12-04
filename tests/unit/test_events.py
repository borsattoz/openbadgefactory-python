from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING, Any

import httpx
import pytest

from openbadgefactory import Client, models
from openbadgefactory import exceptions as exc

if TYPE_CHECKING:
    import respx

    from openbadgefactory import AsyncClient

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


@pytest.mark.parametrize(
    "failure",
    [httpx.Response(503), httpx.ReadTimeout("slow")],
    ids=["server-error", "read-timeout"],
)
def test_issue_is_never_resent(
    client: Client, api: respx.MockRouter, no_sleep: None, failure: Any
) -> None:
    route = api.post(ISSUE).mock(side_effect=[failure, httpx.Response(200, json=OK)])

    with pytest.raises(exc.OBFError):
        client.events.issue("B1", ["a@example.com"])

    assert route.call_count == 1  # the badge may have been issued: no retry


def test_list_defaults(client: Client, api: respx.MockRouter) -> None:
    route = api.get(EVENTS).mock(return_value=event_page("E1", total=1))

    page = client.events.list()

    assert [e.id for e in page.items] == ["E1"]
    assert isinstance(page.items[0], models.EventSummary)
    assert params(route) == {"limit": "1000", "offset": "0"}


def test_list_filters(client: Client, api: respx.MockRouter) -> None:
    route = api.get(EVENTS).mock(return_value=event_page())

    client.events.list(
        event_name="Python",
        email="a@example.com",
        api_consumer_id="moodle-plugin",
        badge_id="B1",
        client_alias_id="ALIAS1",
        log_entry={"course_id": 123, "group": "a"},
        begin=datetime(2026, 1, 1, tzinfo=timezone.utc),
        end=1_800_000_000,
        order_by="desc",
        limit=50,
        offset=100,
    )

    assert params(route) == {
        "event_name": "Python",
        "email": "a@example.com",
        "api_consumer_id": "moodle-plugin",
        "badge_id": "B1",
        "client_alias_id": "ALIAS1",
        "log_entry": "course_id:123,group:a",
        "begin": "1767225600",
        "end": "1800000000",
        "order_by": "desc",
        "limit": "50",
        "offset": "100",
    }


def test_log_entry_filter_as_string(client: Client, api: respx.MockRouter) -> None:
    route = api.get(EVENTS).mock(return_value=event_page())
    client.events.list(log_entry="course_id:123")

    assert params(route)["log_entry"] == "course_id:123"


@pytest.mark.parametrize("log_entry", ["ab", "course id:1", {"course": "a b"}, "x" * 101])
def test_invalid_log_entry_filter(client: Client, log_entry: Any) -> None:
    with pytest.raises(ValueError, match="Invalid log_entry filter"):
        client.events.list(log_entry=log_entry)


def test_list_validates_paging(client: Client) -> None:
    with pytest.raises(ValueError, match="limit"):
        client.events.list(limit=0)

    with pytest.raises(ValueError, match="offset"):
        client.events.list(offset=-1)

    with pytest.raises(ValueError, match="limit"):
        client.events.iter(page_size=1001)


def test_iter_keeps_filters_on_every_page(client: Client, api: respx.MockRouter) -> None:
    route = api.get(EVENTS).mock(
        side_effect=[event_page("E1", "E2", total=3), event_page("E3", total=3)]
    )

    ids = [e.id for e in client.events.iter(badge_id="B1", page_size=2)]

    assert ids == ["E1", "E2", "E3"]
    assert [call.request.url.params["badge_id"] for call in route.calls] == ["B1", "B1"]
    assert [call.request.url.params["offset"] for call in route.calls] == ["0", "2"]


def test_recipients(client: Client, api: respx.MockRouter) -> None:
    route = api.get(f"{EVENTS}/recipient").mock(
        return_value=httpx.Response(200, json={"result": [recipient()], "total": 1})
    )

    page = client.events.recipients(event_id="E1", email="a@example.com")

    assert isinstance(page.items[0], models.Recipient)
    assert page.items[0].assertion_id == "A1"
    assert params(route) == {
        "event_id": "E1",
        "email": "a@example.com",
        "limit": "1000",
        "offset": "0",
    }


def test_iter_recipients(client: Client, api: respx.MockRouter) -> None:
    api.get(f"{EVENTS}/recipient").mock(
        side_effect=[
            httpx.Response(200, json={"result": [recipient("E1"), recipient("E2")]}),
            httpx.Response(200, json={"result": [recipient("E3")]}),
        ]
    )

    events = [r.event_id for r in client.events.iter_recipients(page_size=2)]

    assert events == ["E1", "E2", "E3"]


def test_recipients_checks_event_id(client: Client) -> None:
    with pytest.raises(ValueError, match="Invalid event_id"):
        client.events.recipients(event_id="E/1")


def test_get(client: Client, api: respx.MockRouter) -> None:
    content = {"language": "en", "name": "Python", "description": "d", "criteria": "c"}
    api.get(f"{EVENTS}/E1").mock(
        return_value=httpx.Response(
            200, json={"id": "E1", "issued_on": 0, "badge": {"id": "B1", "content": [content]}}
        )
    )

    event = client.events.get("E1")

    assert isinstance(event, models.Event)
    assert event.badge is not None
    assert event.badge.name == "Python"


def test_revoke(client: Client, api: respx.MockRouter) -> None:
    route = api.put(f"{EVENTS}/E1/revoke").mock(return_value=httpx.Response(200, json=OK))

    client.events.revoke("E1", ["a@example.com"])

    assert sent(route) == {"recipient": ["a@example.com"]}


@pytest.mark.parametrize(("emails", "error"), [("a@example.com", TypeError), ([], ValueError)])
def test_revoke_validates_emails(client: Client, emails: Any, error: type[Exception]) -> None:
    with pytest.raises(error):
        client.events.revoke("E1", emails)


def test_evidence(client: Client, api: respx.MockRouter) -> None:
    api.get(f"{EVENTS}/E1/evidence").mock(
        return_value=httpx.Response(
            200, json={"result": [{"assertion_id": "A1", "evidence": [EVIDENCE]}]}
        )
    )

    result = client.events.evidence("E1")

    assert isinstance(result[0], models.AssertionEvidence)
    assert result[0].evidence is not None
    assert result[0].evidence[0].name == "Final project"


def test_assertion_evidence(client: Client, api: respx.MockRouter) -> None:
    api.get(f"{EVENTS}/E1/evidence/A1").mock(
        return_value=httpx.Response(200, json={"result": [EVIDENCE]})
    )

    result = client.events.assertion_evidence("E1", "A1")

    assert result == [models.Evidence.model_validate(EVIDENCE)]


def test_add_evidence(client: Client, api: respx.MockRouter) -> None:
    route = api.put(f"{EVENTS}/E1/evidence/A1").mock(return_value=httpx.Response(200, json=OK))

    client.events.add_evidence("E1", "A1", [models.EvidenceInput.model_validate(EVIDENCE)])

    assert sent(route) == {"evidence": [EVIDENCE]}


def test_add_evidence_is_not_resent_although_put(
    client: Client, api: respx.MockRouter, no_sleep: None
) -> None:
    route = api.put(f"{EVENTS}/E1/evidence/A1").mock(return_value=httpx.Response(503))

    with pytest.raises(exc.ServerError):
        client.events.add_evidence("E1", "A1", [models.EvidenceInput.model_validate(EVIDENCE)])

    assert route.call_count == 1  # it appends: a retry could duplicate the evidence


def test_add_evidence_needs_items(client: Client) -> None:
    with pytest.raises(ValueError, match="at least one"):
        client.events.add_evidence("E1", "A1", [])


def test_delete_evidence(client: Client, api: respx.MockRouter) -> None:
    route = api.delete(f"{EVENTS}/E1/evidence/A1").mock(return_value=httpx.Response(200, json=OK))

    client.events.delete_evidence("E1", "A1", "https://example.com/work")

    assert params(route) == {"id": "https://example.com/work"}


def test_delete_evidence_checks_url_and_ids(client: Client) -> None:
    with pytest.raises(ValueError, match="evidence_url"):
        client.events.delete_evidence("E1", "A1", "javascript:alert(1)")

    with pytest.raises(ValueError, match="Invalid assertion_id"):
        client.events.delete_evidence("E1", "../A1", "https://example.com/work")


async def test_async_events(aclient: AsyncClient, api: respx.MockRouter) -> None:
    ok = httpx.Response(200, json=OK)
    issue = api.post(ISSUE).mock(return_value=ok)
    api.get(EVENTS).mock(return_value=event_page("E1", total=1))
    api.get(f"{EVENTS}/recipient").mock(
        return_value=httpx.Response(200, json={"result": [recipient()], "total": 1})
    )
    api.get(f"{EVENTS}/E1").mock(return_value=httpx.Response(200, json={"id": "E1"}))
    api.put(f"{EVENTS}/E1/revoke").mock(return_value=ok)
    api.get(f"{EVENTS}/E1/evidence").mock(return_value=httpx.Response(200, json={"result": []}))
    api.get(f"{EVENTS}/E1/evidence/A1").mock(
        return_value=httpx.Response(200, json={"result": [EVIDENCE]})
    )
    api.put(f"{EVENTS}/E1/evidence/A1").mock(return_value=ok)
    api.delete(f"{EVENTS}/E1/evidence/A1").mock(return_value=ok)

    assert (await aclient.events.issue("B1", ["a@example.com"])).resource_id == "E1"
    assert sent(issue)["api_consumer_id"] is None
    assert (await aclient.events.list(badge_id="B1")).total == 1
    assert [e.id async for e in aclient.events.iter()] == ["E1"]
    assert (await aclient.events.recipients(event_id="E1")).items[0].assertion_id == "A1"
    assert [r.email async for r in aclient.events.iter_recipients()] == ["a@example.com"]
    assert (await aclient.events.get("E1")).id == "E1"
    assert (await aclient.events.revoke("E1", ["a@example.com"])).success is True
    assert await aclient.events.evidence("E1") == []
    assert len(await aclient.events.assertion_evidence("E1", "A1")) == 1

    evidence = [models.EvidenceInput.model_validate(EVIDENCE)]

    assert (await aclient.events.add_evidence("E1", "A1", evidence)).success is True

    url = "https://example.com/work"

    assert (await aclient.events.delete_evidence("E1", "A1", url)).success is True
