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
from typing import TYPE_CHECKING, Any, Generic, TypedDict, TypeVar

from pydantic import AliasChoices, BaseModel, Field

from . import _generated as g
from ._base_model import OBFModel

if TYPE_CHECKING:
    from typing_extensions import Unpack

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
    "BadgeChanges",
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


class BadgeChanges(TypedDict, total=False):
    """Fields that [`Badge.to_request`][openbadgefactory.models.Badge.to_request] can change.

    The same fields as [`BadgeRequest`][openbadgefactory.models.BadgeRequest].
    """

    category: list[str] | None
    client_alias_id: list[str] | None
    content: list[BadgeContent]
    draft: bool | None
    email_message: EmailMessage | None
    expires: int | None
    image: str
    intent: str | None
    primary_language: str


# Fields of a badge that a create or update request can set.
_REQUEST_FIELDS = frozenset(g.BadgeInput.model_fields)
# Fields an update must always send: required ones, and those whose request
# default would change the badge (an omitted ``draft`` makes it a draft again).
_FIELDS_TO_KEEP = frozenset({"content", "draft", "expires", "image", "primary_language"})
_PNG_DATA_URL = "data:image/png;base64,"


def _known_fields(value: Any) -> Any:
    """Return ``value`` as plain data, without fields unknown to the spec.

    Models keep fields the API sends beyond the spec (``model_extra``); they
    must not be sent back in a request, which the spec does not allow them in.
    """
    if isinstance(value, BaseModel):
        fields = type(value).model_fields

        return {
            name: _known_fields(getattr(value, name))
            for name in value.model_fields_set
            if name in fields
        }

    if isinstance(value, list):
        return [_known_fields(item) for item in value]

    return value


class Badge(_Timestamps, _LocalizedContent, g.Badge):
    """A full badge, with its content in every language."""

    # The spec marks no response field as required, so the generated id is
    # optional; the API always sends it. Safe to narrow: models are frozen.
    id: g.Id = Field(...)  # pyright: ignore[reportIncompatibleVariableOverride]

    def to_request(self, **changes: Unpack[BadgeChanges]) -> BadgeRequest:
        """Build the request that rewrites this badge, with some changes.

        [`badges.update()`][openbadgefactory.resources.Badges.update] replaces
        the whole badge: a field left out of the request is reset. This copies
        every field of the badge into a
        [`BadgeRequest`][openbadgefactory.models.BadgeRequest], so that only
        what you pass in ``changes`` is different:

        ```python
        badge = client.badges.get("BADGE_ID")
        request = badge.to_request(category=[*(badge.category or []), "python"])
        client.badges.update(badge.id, request)
        ```

        Fields sent by the API beyond the spec are not copied.

        Args:
            **changes: New values for fields of the request; they are
                validated like the request itself.

        Returns:
            The request for [`badges.update()`][openbadgefactory.resources.Badges.update];
                or for [`badges.create()`][openbadgefactory.resources.Badges.create],
                to make a copy of the badge.

        Raises:
            TypeError: A change names a field that a request cannot set.
            ValueError: The API did not send a field the request must keep,
                such as ``draft``, or the image is not a PNG; pass it in
                ``changes``.
            pydantic.ValidationError: A change has an invalid value.

        """
        unknown = changes.keys() - _REQUEST_FIELDS

        if unknown:
            raise TypeError(f"to_request() got unexpected field(s): {', '.join(sorted(unknown))}")

        data: dict[str, Any] = {
            name: _known_fields(getattr(self, name))
            for name in self.model_fields_set & _REQUEST_FIELDS
        }
        data.update(changes)

        missing = _FIELDS_TO_KEEP - data.keys()

        if missing:
            names = ", ".join(sorted(missing))

            raise ValueError(
                f"the badge was received without {names}: pass them to to_request(), "
                "or the update would reset them"
            )

        image = data["image"]

        if not (isinstance(image, str) and image.startswith(_PNG_DATA_URL)):
            kind = image.split(";", 1)[0] if isinstance(image, str) else type(image).__name__

            raise ValueError(
                f"badges can only be updated with a PNG image, this one is {kind!r}: "
                "pass image='data:image/png;base64,...' to to_request()"
            )

        return BadgeRequest.model_validate(data)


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
