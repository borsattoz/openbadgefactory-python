"""Issuing events: ``client.events``.

An *event* is one issuing of a badge to one or more recipients; each recipient
gets an *assertion* (the issued badge), which can carry evidence.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Literal

from .._base import RequestSpec
from .._response import parse_model
from ..models import (
    AssertionEvidence,
    Event,
    EventSummary,
    Evidence,
    IssueRecipient,
    IssueRequest,
    OperationResult,
    Page,
    Recipient,
    RevokeRequest,
)
from ._common import (
    MAX_PAGE_SIZE,
    apaginate,
    check_emails,
    check_id,
    check_limit,
    check_offset,
    log_entry_filter,
    paginate,
    query,
    timestamp,
)

if TYPE_CHECKING:
    import builtins
    from collections.abc import AsyncIterator, Iterator, Mapping, Sequence
    from datetime import datetime

    from .._client import AsyncClient, Client
    from ..models import EmailMessage, EvidenceInput

__all__ = ["AsyncEvents", "Events"]

OrderBy = Literal["asc", "desc"]


def _evidence_list(body: Any) -> list[Evidence]:
    return parse_model(body, Page[Evidence]).items


def _assertion_evidence_list(body: Any) -> list[AssertionEvidence]:
    return parse_model(body, Page[AssertionEvidence]).items


class _EventSpecs:
    """Request builders shared by ``Events`` and ``AsyncEvents``."""

    _client_id: str
    _api_consumer_id: str | None

    def _path(self, *parts: str) -> str:
        return "/".join(("/v2/event", self._client_id, *parts))

    @staticmethod
    def _filters(
        *,
        event_name: str | None,
        email: str | None,
        api_consumer_id: str | None,
        badge_id: str | None,
        client_alias_id: str | None,
        log_entry: str | Mapping[str, str | int] | None,
        begin: datetime | int | None,
        end: datetime | int | None,
        order_by: OrderBy | None,
    ) -> dict[str, Any]:
        """Search filters shared by events and recipients; ``None`` means "any"."""
        return query(
            event_name=event_name,
            email=email,
            api_consumer_id=api_consumer_id,
            badge_id=check_id(badge_id, "badge_id") if badge_id is not None else None,
            client_alias_id=(
                check_id(client_alias_id, "client_alias_id")
                if client_alias_id is not None
                else None
            ),
            log_entry=log_entry_filter(log_entry),
            begin=timestamp(begin, "begin"),
            end=timestamp(end, "end"),
            order_by=order_by,
        )

    def _list_spec(
        self, filters: dict[str, Any], limit: int, offset: int
    ) -> RequestSpec[Page[EventSummary]]:
        return RequestSpec(
            "GET",
            self._path(),
            params={**filters, "limit": check_limit(limit), "offset": check_offset(offset)},
            parse=lambda body: parse_model(body, Page[EventSummary]),
        )

    def _recipients_spec(
        self, filters: dict[str, Any], event_id: str | None, limit: int, offset: int
    ) -> RequestSpec[Page[Recipient]]:
        params = {**filters, "limit": check_limit(limit), "offset": check_offset(offset)}

        if event_id is not None:
            params["event_id"] = check_id(event_id, "event_id")

        return RequestSpec(
            "GET",
            self._path("recipient"),
            params=params,
            parse=lambda body: parse_model(body, Page[Recipient]),
        )

    def _get_spec(self, event_id: str) -> RequestSpec[Event]:
        return RequestSpec(
            "GET",
            self._path(check_id(event_id, "event_id")),
            parse=lambda body: parse_model(body, Event),
        )

    def _issue_spec(
        self,
        badge_id: str,
        recipients: Sequence[str | IssueRecipient],
        *,
        api_consumer_id: str | None,
        event_name: str | None,
        issued_on: datetime | int | None,
        expires_on: datetime | int | None,
        client_alias_id: str | None,
        log_entry: Mapping[str, Any] | None,
        criteria_add: str | None,
        send_email: bool | None,
        show_report: bool | None,
        email_message: EmailMessage | None,
    ) -> RequestSpec[OperationResult]:
        if isinstance(recipients, str):
            raise TypeError("recipients must be a list, not a string")

        if client_alias_id is not None:
            check_id(client_alias_id, "client_alias_id")

        optional = {
            "event_name": event_name,
            "issued_on": timestamp(issued_on, "issued_on"),
            "expires_on": timestamp(expires_on, "expires_on"),
            "client_alias_id": client_alias_id,
            "log_entry": dict(log_entry) if log_entry is not None else None,
            "criteria_add": criteria_add,
            "send_email": send_email,
            "show_report": show_report,
            "email_message": email_message,
        }

        request = IssueRequest(
            recipient=[
                IssueRecipient(email=r, name=None) if isinstance(r, str) else r for r in recipients
            ],
            # Required by the API, even when null: always sent.
            api_consumer_id=api_consumer_id or self._api_consumer_id,
            **{key: value for key, value in optional.items() if value is not None},
        )

        return RequestSpec(
            "POST",
            self._path(check_id(badge_id, "badge_id"), "issue"),
            json=request.to_payload(),
            parse=lambda body: parse_model(body, OperationResult),
        )

    def _revoke_spec(self, event_id: str, emails: Sequence[str]) -> RequestSpec[OperationResult]:
        request = RevokeRequest(recipient=check_emails(emails, "emails"))

        return RequestSpec(
            "PUT",
            self._path(check_id(event_id, "event_id"), "revoke"),
            json=request.to_payload(),
            parse=lambda body: parse_model(body, OperationResult),
        )

    def _evidence_spec(self, event_id: str) -> RequestSpec[list[AssertionEvidence]]:
        return RequestSpec(
            "GET",
            self._path(check_id(event_id, "event_id"), "evidence"),
            parse=_assertion_evidence_list,
        )

    def _assertion_evidence_path(self, event_id: str, assertion_id: str) -> str:
        return self._path(
            check_id(event_id, "event_id"), "evidence", check_id(assertion_id, "assertion_id")
        )

    def _assertion_evidence_spec(
        self, event_id: str, assertion_id: str
    ) -> RequestSpec[list[Evidence]]:
        return RequestSpec(
            "GET", self._assertion_evidence_path(event_id, assertion_id), parse=_evidence_list
        )

    def _add_evidence_spec(
        self, event_id: str, assertion_id: str, evidence: Sequence[Evidence | EvidenceInput]
    ) -> RequestSpec[OperationResult]:
        if not evidence:
            raise ValueError("evidence must contain at least one item")

        return RequestSpec(
            "PUT",
            self._assertion_evidence_path(event_id, assertion_id),
            json={"evidence": [item.to_payload() for item in evidence]},
            parse=lambda body: parse_model(body, OperationResult),
            # The API appends to the existing evidence: sending twice duplicates it.
            idempotent=False,
        )

    def _delete_evidence_spec(
        self, event_id: str, assertion_id: str, evidence_url: str
    ) -> RequestSpec[OperationResult]:
        if not evidence_url.startswith(("http://", "https://")):
            raise ValueError(f"evidence_url must be an http(s) URL, got {evidence_url!r}")

        return RequestSpec(
            "DELETE",
            self._assertion_evidence_path(event_id, assertion_id),
            params={"id": evidence_url},
            parse=lambda body: parse_model(body, OperationResult),
        )


class Events(_EventSpecs):
    """Issuing events: issue badges, search events and recipients, revoke, evidence.

    Reached as ``client.events``; not meant to be created directly.
    """

    def __init__(self, client: Client) -> None:
        self._client = client
        self._client_id = client.client_id
        self._api_consumer_id = client.api_consumer_id

    def issue(
        self,
        badge_id: str,
        recipients: Sequence[str | IssueRecipient],
        *,
        api_consumer_id: str | None = None,
        event_name: str | None = None,
        issued_on: datetime | int | None = None,
        expires_on: datetime | int | None = None,
        client_alias_id: str | None = None,
        log_entry: Mapping[str, Any] | None = None,
        criteria_add: str | None = None,
        send_email: bool | None = None,
        show_report: bool | None = None,
        email_message: EmailMessage | None = None,
    ) -> OperationResult:
        """Issue a badge; the new event id is in ``resource_id`` of the result.

        This call is never retried after it may have reached the API, so a
        badge cannot be issued twice by the client itself.

        Args:
            badge_id: The badge to issue.
            recipients: E-mail addresses, or
                [`IssueRecipient`][openbadgefactory.models.IssueRecipient] objects
                to also set the name, ``show_name`` and evidence. 1-10000.
            api_consumer_id: Overrides the client's ``api_consumer_id`` for this call.
            event_name: Name of the issuing event.
            issued_on: Issuing time; default now. Datetimes must be timezone-aware.
            expires_on: Expiry time; default the badge's own expiry period, if any.
            client_alias_id: Issue as one of your sub-organisations.
            log_entry: Free data stored with the event, searchable later, e.g.
                ``{"course_id": 123}``.
            criteria_add: Text added to the badge criteria for this event.
            send_email: Notify recipients by e-mail (API default: yes).
            show_report: Show the event in reports (API default: yes).
            email_message: Custom notification e-mail; default the badge's own.

        """
        return self._client._execute(
            self._issue_spec(
                badge_id,
                recipients,
                api_consumer_id=api_consumer_id,
                event_name=event_name,
                issued_on=issued_on,
                expires_on=expires_on,
                client_alias_id=client_alias_id,
                log_entry=log_entry,
                criteria_add=criteria_add,
                send_email=send_email,
                show_report=show_report,
                email_message=email_message,
            )
        )

    def list(
        self,
        *,
        event_name: str | None = None,
        email: str | None = None,
        api_consumer_id: str | None = None,
        badge_id: str | None = None,
        client_alias_id: str | None = None,
        log_entry: str | Mapping[str, str | int] | None = None,
        begin: datetime | int | None = None,
        end: datetime | int | None = None,
        order_by: OrderBy | None = None,
        limit: int = MAX_PAGE_SIZE,
        offset: int = 0,
    ) -> Page[EventSummary]:
        """Return one page of issuing events matching every given filter.

        ``begin`` and ``end`` limit the issuing time; ``log_entry`` matches the
        data stored at issue time, e.g. ``{"course_id": 123}``.
        """
        filters = self._filters(
            event_name=event_name,
            email=email,
            api_consumer_id=api_consumer_id,
            badge_id=badge_id,
            client_alias_id=client_alias_id,
            log_entry=log_entry,
            begin=begin,
            end=end,
            order_by=order_by,
        )

        return self._client._execute(self._list_spec(filters, limit, offset))

    def iter(
        self,
        *,
        event_name: str | None = None,
        email: str | None = None,
        api_consumer_id: str | None = None,
        badge_id: str | None = None,
        client_alias_id: str | None = None,
        log_entry: str | Mapping[str, str | int] | None = None,
        begin: datetime | int | None = None,
        end: datetime | int | None = None,
        order_by: OrderBy | None = None,
        page_size: int = MAX_PAGE_SIZE,
    ) -> Iterator[EventSummary]:
        """Iterate over every matching event, fetching further pages only when needed."""
        filters = self._filters(
            event_name=event_name,
            email=email,
            api_consumer_id=api_consumer_id,
            badge_id=badge_id,
            client_alias_id=client_alias_id,
            log_entry=log_entry,
            begin=begin,
            end=end,
            order_by=order_by,
        )

        check_limit(page_size)

        return paginate(
            lambda limit, offset: self._client._execute(self._list_spec(filters, limit, offset)),
            page_size,
        )

    def recipients(
        self,
        *,
        event_id: str | None = None,
        event_name: str | None = None,
        email: str | None = None,
        api_consumer_id: str | None = None,
        badge_id: str | None = None,
        client_alias_id: str | None = None,
        log_entry: str | Mapping[str, str | int] | None = None,
        begin: datetime | int | None = None,
        end: datetime | int | None = None,
        order_by: OrderBy | None = None,
        limit: int = MAX_PAGE_SIZE,
        offset: int = 0,
    ) -> Page[Recipient]:
        """Return one page of recipients (issued badges) matching every given filter."""
        filters = self._filters(
            event_name=event_name,
            email=email,
            api_consumer_id=api_consumer_id,
            badge_id=badge_id,
            client_alias_id=client_alias_id,
            log_entry=log_entry,
            begin=begin,
            end=end,
            order_by=order_by,
        )

        return self._client._execute(self._recipients_spec(filters, event_id, limit, offset))

    def iter_recipients(
        self,
        *,
        event_id: str | None = None,
        event_name: str | None = None,
        email: str | None = None,
        api_consumer_id: str | None = None,
        badge_id: str | None = None,
        client_alias_id: str | None = None,
        log_entry: str | Mapping[str, str | int] | None = None,
        begin: datetime | int | None = None,
        end: datetime | int | None = None,
        order_by: OrderBy | None = None,
        page_size: int = MAX_PAGE_SIZE,
    ) -> Iterator[Recipient]:
        """Iterate over every matching recipient, fetching further pages only when needed."""
        filters = self._filters(
            event_name=event_name,
            email=email,
            api_consumer_id=api_consumer_id,
            badge_id=badge_id,
            client_alias_id=client_alias_id,
            log_entry=log_entry,
            begin=begin,
            end=end,
            order_by=order_by,
        )

        check_limit(page_size)

        return paginate(
            lambda limit, offset: self._client._execute(
                self._recipients_spec(filters, event_id, limit, offset)
            ),
            page_size,
        )

    def get(self, event_id: str) -> Event:
        """Fetch one issuing event, with a snapshot of the badge as it was issued."""
        return self._client._execute(self._get_spec(event_id))

    def revoke(self, event_id: str, emails: Sequence[str]) -> OperationResult:
        """Revoke the badge issued by ``event_id`` to the given e-mail addresses."""
        return self._client._execute(self._revoke_spec(event_id, emails))

    def evidence(self, event_id: str) -> builtins.list[AssertionEvidence]:
        """Return the evidence of every badge issued by an event, per recipient."""
        return self._client._execute(self._evidence_spec(event_id))

    def assertion_evidence(self, event_id: str, assertion_id: str) -> builtins.list[Evidence]:
        """Return the evidence of one issued badge (see ``Recipient.assertion_id``)."""
        return self._client._execute(self._assertion_evidence_spec(event_id, assertion_id))

    def add_evidence(
        self, event_id: str, assertion_id: str, evidence: Sequence[Evidence | EvidenceInput]
    ) -> OperationResult:
        """Add evidence to one issued badge; existing evidence is kept.

        Not retried after it may have reached the API: a retry could add the
        same evidence twice.
        """
        return self._client._execute(self._add_evidence_spec(event_id, assertion_id, evidence))

    def delete_evidence(
        self, event_id: str, assertion_id: str, evidence_url: str
    ) -> OperationResult:
        """Delete one piece of evidence, identified by its URL (``Evidence.id``)."""
        return self._client._execute(
            self._delete_evidence_spec(event_id, assertion_id, evidence_url)
        )


class AsyncEvents(_EventSpecs):
    """Issuing events (async): ``client.events``.

    Same methods as [`Events`][openbadgefactory.resources.Events], to be awaited.
    """

    def __init__(self, client: AsyncClient) -> None:
        self._client = client
        self._client_id = client.client_id
        self._api_consumer_id = client.api_consumer_id

    async def issue(
        self,
        badge_id: str,
        recipients: Sequence[str | IssueRecipient],
        *,
        api_consumer_id: str | None = None,
        event_name: str | None = None,
        issued_on: datetime | int | None = None,
        expires_on: datetime | int | None = None,
        client_alias_id: str | None = None,
        log_entry: Mapping[str, Any] | None = None,
        criteria_add: str | None = None,
        send_email: bool | None = None,
        show_report: bool | None = None,
        email_message: EmailMessage | None = None,
    ) -> OperationResult:
        """Issue a badge; see [`Events.issue`][openbadgefactory.resources.Events.issue]."""
        return await self._client._execute(
            self._issue_spec(
                badge_id,
                recipients,
                api_consumer_id=api_consumer_id,
                event_name=event_name,
                issued_on=issued_on,
                expires_on=expires_on,
                client_alias_id=client_alias_id,
                log_entry=log_entry,
                criteria_add=criteria_add,
                send_email=send_email,
                show_report=show_report,
                email_message=email_message,
            )
        )

    async def list(
        self,
        *,
        event_name: str | None = None,
        email: str | None = None,
        api_consumer_id: str | None = None,
        badge_id: str | None = None,
        client_alias_id: str | None = None,
        log_entry: str | Mapping[str, str | int] | None = None,
        begin: datetime | int | None = None,
        end: datetime | int | None = None,
        order_by: OrderBy | None = None,
        limit: int = MAX_PAGE_SIZE,
        offset: int = 0,
    ) -> Page[EventSummary]:
        """Return one page of issuing events.

        See [`Events.list`][openbadgefactory.resources.Events.list].
        """
        filters = self._filters(
            event_name=event_name,
            email=email,
            api_consumer_id=api_consumer_id,
            badge_id=badge_id,
            client_alias_id=client_alias_id,
            log_entry=log_entry,
            begin=begin,
            end=end,
            order_by=order_by,
        )
        return await self._client._execute(self._list_spec(filters, limit, offset))

    def iter(
        self,
        *,
        event_name: str | None = None,
        email: str | None = None,
        api_consumer_id: str | None = None,
        badge_id: str | None = None,
        client_alias_id: str | None = None,
        log_entry: str | Mapping[str, str | int] | None = None,
        begin: datetime | int | None = None,
        end: datetime | int | None = None,
        order_by: OrderBy | None = None,
        page_size: int = MAX_PAGE_SIZE,
    ) -> AsyncIterator[EventSummary]:
        """Iterate over every matching event: ``async for event in client.events.iter()``."""
        filters = self._filters(
            event_name=event_name,
            email=email,
            api_consumer_id=api_consumer_id,
            badge_id=badge_id,
            client_alias_id=client_alias_id,
            log_entry=log_entry,
            begin=begin,
            end=end,
            order_by=order_by,
        )
        check_limit(page_size)
        return apaginate(
            lambda limit, offset: self._client._execute(self._list_spec(filters, limit, offset)),
            page_size,
        )

    async def recipients(
        self,
        *,
        event_id: str | None = None,
        event_name: str | None = None,
        email: str | None = None,
        api_consumer_id: str | None = None,
        badge_id: str | None = None,
        client_alias_id: str | None = None,
        log_entry: str | Mapping[str, str | int] | None = None,
        begin: datetime | int | None = None,
        end: datetime | int | None = None,
        order_by: OrderBy | None = None,
        limit: int = MAX_PAGE_SIZE,
        offset: int = 0,
    ) -> Page[Recipient]:
        """Return one page of recipients.

        See [`Events.recipients`][openbadgefactory.resources.Events.recipients].
        """
        filters = self._filters(
            event_name=event_name,
            email=email,
            api_consumer_id=api_consumer_id,
            badge_id=badge_id,
            client_alias_id=client_alias_id,
            log_entry=log_entry,
            begin=begin,
            end=end,
            order_by=order_by,
        )

        return await self._client._execute(self._recipients_spec(filters, event_id, limit, offset))

    def iter_recipients(
        self,
        *,
        event_id: str | None = None,
        event_name: str | None = None,
        email: str | None = None,
        api_consumer_id: str | None = None,
        badge_id: str | None = None,
        client_alias_id: str | None = None,
        log_entry: str | Mapping[str, str | int] | None = None,
        begin: datetime | int | None = None,
        end: datetime | int | None = None,
        order_by: OrderBy | None = None,
        page_size: int = MAX_PAGE_SIZE,
    ) -> AsyncIterator[Recipient]:
        """Iterate over every matching recipient (async)."""
        filters = self._filters(
            event_name=event_name,
            email=email,
            api_consumer_id=api_consumer_id,
            badge_id=badge_id,
            client_alias_id=client_alias_id,
            log_entry=log_entry,
            begin=begin,
            end=end,
            order_by=order_by,
        )
        check_limit(page_size)
        return apaginate(
            lambda limit, offset: self._client._execute(
                self._recipients_spec(filters, event_id, limit, offset)
            ),
            page_size,
        )

    async def get(self, event_id: str) -> Event:
        """Fetch one issuing event; see [`Events.get`][openbadgefactory.resources.Events.get]."""
        return await self._client._execute(self._get_spec(event_id))

    async def revoke(self, event_id: str, emails: Sequence[str]) -> OperationResult:
        """Revoke an issued badge.

        See [`Events.revoke`][openbadgefactory.resources.Events.revoke].
        """
        return await self._client._execute(self._revoke_spec(event_id, emails))

    async def evidence(self, event_id: str) -> builtins.list[AssertionEvidence]:
        """Return the evidence of an event.

        See [`Events.evidence`][openbadgefactory.resources.Events.evidence].
        """
        return await self._client._execute(self._evidence_spec(event_id))

    async def assertion_evidence(self, event_id: str, assertion_id: str) -> builtins.list[Evidence]:
        """Return the evidence of one issued badge.

        See [`Events.assertion_evidence`][openbadgefactory.resources.Events.assertion_evidence].
        """
        return await self._client._execute(self._assertion_evidence_spec(event_id, assertion_id))

    async def add_evidence(
        self, event_id: str, assertion_id: str, evidence: Sequence[Evidence | EvidenceInput]
    ) -> OperationResult:
        """Add evidence to one issued badge.

        See [`Events.add_evidence`][openbadgefactory.resources.Events.add_evidence].
        """
        return await self._client._execute(
            self._add_evidence_spec(event_id, assertion_id, evidence)
        )

    async def delete_evidence(
        self, event_id: str, assertion_id: str, evidence_url: str
    ) -> OperationResult:
        """Delete one piece of evidence.

        See [`Events.delete_evidence`][openbadgefactory.resources.Events.delete_evidence].
        """
        return await self._client._execute(
            self._delete_evidence_spec(event_id, assertion_id, evidence_url)
        )
