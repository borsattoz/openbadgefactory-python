"""Public models of the Open Badge Factory API.

The classes are generated from the pinned OpenAPI spec (``_generated.py``);
this module gives them **stable public names** and adds a few conveniences.
Always import models from here, never from ``_generated.py``: generated names
follow the spec (inline schemas get names like ``ResultItem1``) and can change
when the spec is updated, while the names below are part of the public API.

Naming conventions:

- ``*Summary``: the short form returned by list endpoints.
- ``*Request``: request bodies you can build and pass to the client.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING, Generic, TypeVar

from pydantic import AliasChoices, Field

from . import _generated as g
from ._base_model import OBFModel

__all__ = [
    "Alignment",
    "Application",
    "ApplicationCounts",
    "ApplicationFeedback",
    "ApplicationPage",
    "ApplicationRevision",
    "ApplicationRevisionRef",
    "ApplicationSummary",
    "ApproveApplicationRequest",
    "AssertionEvidence",
    "Badge",
    "BadgeContent",
    "BadgeCreator",
    "BadgeImage",
    "BadgeRequest",
    "BadgeSummary",
    "ClientAlias",
    "EarnableBadge",
    "EarnableBadgeSummary",
    "EmailMessage",
    "Event",
    "EventBadge",
    "EventSummary",
    "Evidence",
    "EvidenceInput",
    "FormField",
    "ImageFile",
    "IssueRecipient",
    "IssueRequest",
    "OperationResult",
    "Organisation",
    "Page",
    "Recipient",
    "RejectApplicationRequest",
    "ReviseApplicationRequest",
    "RevokeRequest",
]


def _to_datetime(timestamp: int | None) -> datetime | None:
    """Convert an OBF Unix timestamp to an aware UTC datetime."""
    return None if timestamp is None else datetime.fromtimestamp(timestamp, tz=timezone.utc)


class _Timestamps:
    """``created_at`` / ``modified_at`` for models with ``ctime`` / ``mtime``."""

    if TYPE_CHECKING:
        ctime: int | None
        mtime: int | None

    @property
    def created_at(self) -> datetime | None:
        """Creation time (``ctime``) as an aware UTC datetime."""
        return _to_datetime(self.ctime)

    @property
    def modified_at(self) -> datetime | None:
        """Last modification time (``mtime``) as an aware UTC datetime."""
        return _to_datetime(self.mtime)


class _IssuingTimes:
    """``issued_at`` / ``expires_at`` for models with ``issued_on`` / ``expires_on``."""

    if TYPE_CHECKING:
        issued_on: int | None
        expires_on: int | None

    @property
    def issued_at(self) -> datetime | None:
        """Issuing time (``issued_on``) as an aware UTC datetime."""
        return _to_datetime(self.issued_on)

    @property
    def expires_at(self) -> datetime | None:
        """Expiry time (``expires_on``) as an aware UTC datetime, if the badge expires."""
        return _to_datetime(self.expires_on)


class _LocalizedContent:
    """Pick the badge content (name, description, criteria) for a language.

    Full badge objects have no top-level ``name``: texts live in ``content``,
    one entry per language.
    """

    if TYPE_CHECKING:
        content: list[g.BadgeContent] | None
        primary_language: str | None

    def content_for(self, language: str | None = None) -> g.BadgeContent | None:
        """Content in ``language``, else in the primary language, else in the first one."""
        contents = self.content or []

        for wanted in (language, self.primary_language):
            if wanted:
                for item in contents:
                    if item.language.lower() == wanted.lower():
                        return item

        return contents[0] if contents else None

    @property
    def name(self) -> str | None:
        """Badge name in the primary language."""
        content = self.content_for()

        return content.name if content else None

    @property
    def languages(self) -> list[str]:
        """Languages the badge content is available in, e.g. ``["en", "it"]``."""
        return [item.language for item in self.content or []]


# "Client" in the spec is your organisation; renamed so it does not clash with
# the HTTP client class.
class Organisation(_Timestamps, g.Client):
    """Your organisation's data (``GET /v2/client/{client_id}``)."""


class ClientAlias(_Timestamps, g.ResultItem):
    """A sub-organisation (client alias) of your organisation."""


BadgeContent = g.BadgeContent
Alignment = g.Alignment
BadgeCreator = g.Creator
EmailMessage = g.IssuingEmailMessage


class BadgeSummary(_Timestamps, g.BadgeListElement):
    """A badge as returned by ``badges.list()``: has ``name`` but no full content."""

    # The spec marks no response field as required, so the generated id is
    # optional; the API always sends it. Safe to narrow: models are frozen.
    id: g.Id = Field(...)  # pyright: ignore[reportIncompatibleVariableOverride]


class Badge(_Timestamps, _LocalizedContent, g.Badge):
    """A full badge, with its content in every language."""

    # The spec marks no response field as required, so the generated id is
    # optional; the API always sends it. Safe to narrow: models are frozen.
    id: g.Id = Field(...)  # pyright: ignore[reportIncompatibleVariableOverride]


class BadgeImage(_Timestamps, g.ResultItem1):
    """An unbaked badge image (``badges.images()``)."""

    # The spec marks no response field as required, so the generated id is
    # optional; the API always sends it. Safe to narrow: models are frozen.
    id: g.Id = Field(...)  # pyright: ignore[reportIncompatibleVariableOverride]


class BadgeRequest(g.BadgeInput):
    """Body to create or update a badge."""


Evidence = g.Evidence
EvidenceInput = g.EvidenceInput


class EventBadge(_LocalizedContent, g.Badge1):
    """Snapshot of a badge as it was when the event issued it."""


class EventSummary(_Timestamps, _IssuingTimes, g.EventListElement):
    """An issuing event as returned by ``events.list()``."""

    # The spec marks no response field as required, so the generated id is
    # optional; the API always sends it. Safe to narrow: models are frozen.
    id: g.Id = Field(...)  # pyright: ignore[reportIncompatibleVariableOverride]


class Event(_Timestamps, _IssuingTimes, g.Event):
    """A single issuing event, with the badge snapshot."""

    # The spec marks no response field as required, so the generated id is
    # optional; the API always sends it. Safe to narrow: models are frozen.
    id: g.Id = Field(...)  # pyright: ignore[reportIncompatibleVariableOverride]

    # Narrow the generated type (Badge1) to add helpers. Safe because models are
    # frozen: pyright cannot know that and treats the field as mutable.
    badge: EventBadge | None = None  # pyright: ignore[reportIncompatibleVariableOverride]


class Recipient(_IssuingTimes, g.EventRecipient):
    """A recipient of an issued badge (``events.recipients()``)."""

    # Required, unlike in the spec (see BadgeSummary): every issued badge has them.
    event_id: g.Id = Field(...)  # pyright: ignore[reportIncompatibleVariableOverride]
    assertion_id: g.Id = Field(...)  # pyright: ignore[reportIncompatibleVariableOverride]
    email: g.Email = Field(...)  # pyright: ignore[reportIncompatibleVariableOverride]


class AssertionEvidence(g.ResultItem2):
    """Evidence attached to one issued badge (assertion) of an event."""

    # Required, unlike in the spec (see BadgeSummary).
    assertion_id: g.Id = Field(...)  # pyright: ignore[reportIncompatibleVariableOverride]


class IssueRecipient(g.RecipientItem):
    """One recipient for [`Events.issue`][openbadgefactory.resources.Events.issue].

    ``name`` is required by the API, but may be ``None``.
    """


class IssueRequest(g.V2EventClientIdBadgeIdIssuePostRequest):
    """Body to issue a badge. ``api_consumer_id`` is required by the API."""


class RevokeRequest(g.V2EventClientIdEventIdRevokePutRequest):
    """Body to revoke an issued badge for some recipients' e-mails."""


FormField = g.FormItem
ApplicationRevisionRef = g.RevisionHistoryItem
ApplicationFeedback = g.FeedbackItem
ApplicationCounts = g.Count


class EarnableBadgeSummary(_Timestamps, g.EarnableBadgeListElement):
    """An earnable badge (badge with an application form), short form."""


class EarnableBadge(_Timestamps, g.EarnableBadge):
    """An earnable badge, with its application form."""


class ApplicationSummary(_Timestamps, g.EarnableApplicationListElement):
    """An application for an earnable badge, short form."""


class Application(_Timestamps, g.EarnableApplication):
    """An application for an earnable badge, with form answers and feedback."""


class ApplicationRevision(g.EarnableApplicationRevision):
    """A previous version of an application."""


class ApproveApplicationRequest(g.V2EarnablebadgeClientIdEarnableIdApplicationIdApprovePutRequest):
    """Body to approve an application (this issues the badge)."""


class RejectApplicationRequest(g.V2EarnablebadgeClientIdEarnableIdApplicationIdRejectPutRequest):
    """Body to reject an application."""


class ReviseApplicationRequest(g.V2EarnablebadgeClientIdEarnableIdApplicationIdRevisePutRequest):
    """Body to send an application back to the applicant for revision."""


OperationResult = g.OperationResult

ItemT = TypeVar("ItemT", bound=OBFModel)


class Page(OBFModel, Generic[ItemT]):
    """One page of a list endpoint.

    The API wraps lists as ``{"result": [...], "total": n}``; ``total`` (the
    count across all pages) is missing on some endpoints.
    """

    items: list[ItemT] = Field(
        default_factory=list, validation_alias=AliasChoices("result", "items")
    )
    total: int | None = None


class ImageFile(OBFModel):
    """A downloaded image: raw bytes and their media type.

    Save it with ``Path(f"badge{image.extension}").write_bytes(image.content)``.
    """

    content: bytes
    content_type: str

    @property
    def media_type(self) -> str:
        """``content_type`` without parameters, lowercase (e.g. ``image/svg+xml``)."""
        return self.content_type.split(";", 1)[0].strip().lower()

    @property
    def extension(self) -> str:
        """File extension for the media type: ``.png``, ``.svg``, or ``""`` if unknown."""
        return _IMAGE_EXTENSIONS.get(self.media_type, "")


_IMAGE_EXTENSIONS = {"image/png": ".png", "image/svg+xml": ".svg"}


class ApplicationPage(Page[ApplicationSummary]):
    """A page of applications, with per-status counts instead of ``total``."""

    counts: ApplicationCounts | None = Field(
        default=None, validation_alias=AliasChoices("count", "counts")
    )
