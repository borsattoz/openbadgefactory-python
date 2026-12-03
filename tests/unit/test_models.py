from __future__ import annotations

from datetime import datetime, timezone

import pytest
from pydantic import BaseModel, ValidationError

from openbadgefactory import models
from openbadgefactory._base_model import OBFModel

CONTENT_EN = {"language": "en", "name": "Python", "description": "d", "criteria": "c"}
CONTENT_IT = {"language": "it", "name": "Pitone", "description": "d", "criteria": "c"}


# Inline schemas get positional names in _generated.py (ResultItem1, Badge1...).
# If a spec update shifts them, an alias in models.py could silently point to a
# different schema: these field sets make such a change fail loudly instead.
@pytest.mark.parametrize(
    ("model", "fields"),
    [
        (
            models.ClientAlias,
            {"id", "name", "email", "reply_to", "url", "description", "ctime", "mtime"},
        ),
        (models.BadgeImage, {"id", "image", "ctime", "mtime"}),
        (models.AssertionEvidence, {"assertion_id", "email", "evidence"}),
        (
            models.EventBadge,
            {"id", "image", "primary_language", "content", "creator"},
        ),
        (models.IssueRecipient, {"email", "name", "show_name", "evidence"}),
        (models.ApplicationCounts, {"pending", "approved", "rejected", "revised"}),
        (models.RevokeRequest, {"recipient"}),
    ],
)
def test_inline_schema_aliases_point_to_the_right_schema(
    model: type[BaseModel], fields: set[str]
) -> None:
    assert set(model.model_fields) == fields


@pytest.mark.parametrize("name", models.__all__)
def test_public_models_share_the_base_config(name: str) -> None:
    obj = getattr(models, name)
    assert issubclass(obj, OBFModel)
    assert obj.model_config.get("extra") == "allow"


def test_badge_content_for_language() -> None:
    badge = models.Badge.model_validate(
        {"id": "B1", "primary_language": "it", "content": [CONTENT_EN, CONTENT_IT]}
    )

    assert badge.name == "Pitone"  # primary language

    content = badge.content_for("EN")
    assert content is not None
    assert content.name == "Python"

    fallback = badge.content_for("fr")

    assert fallback is not None
    assert fallback.name == "Pitone"  # falls back to primary language
    assert badge.languages == ["en", "it"]


def test_badge_without_content() -> None:
    badge = models.Badge.model_validate({"id": "B1"})

    assert badge.content_for() is None
    assert badge.name is None
    assert badge.languages == []


def test_first_content_when_primary_language_missing() -> None:
    badge = models.Badge.model_validate({"id": "B1", "content": [CONTENT_EN, CONTENT_IT]})

    assert badge.name == "Python"


def test_event_badge_snapshot_has_helpers() -> None:
    event = models.Event.model_validate(
        {"id": "E1", "issued_on": 0, "badge": {"id": "B1", "content": [CONTENT_EN]}}
    )
    assert isinstance(event.badge, models.EventBadge)
    assert event.badge.name == "Python"
    assert event.issued_at == datetime(1970, 1, 1, tzinfo=timezone.utc)
    assert event.expires_at is None


def test_timestamps_are_utc_datetimes() -> None:
    summary = models.BadgeSummary.model_validate({"id": "B1", "ctime": 1_700_000_000})

    assert summary.created_at == datetime(2023, 11, 14, 22, 13, 20, tzinfo=timezone.utc)
    assert summary.modified_at is None


def test_unknown_fields_are_kept() -> None:
    summary = models.BadgeSummary.model_validate({"id": "B1", "new_field": 1})

    assert summary.model_extra == {"new_field": 1}


def test_spec_constraints_are_validated() -> None:
    with pytest.raises(ValidationError):
        models.BadgeSummary.model_validate({"id": "not a valid id!"})


def test_models_are_frozen() -> None:
    summary = models.BadgeSummary.model_validate({"id": "B1"})

    with pytest.raises(ValidationError):
        summary.id = "B2"  # type: ignore[misc]

    assert summary.model_copy(update={"id": "B2"}).id == "B2"


def test_page_parses_api_wrapper() -> None:
    page = models.Page[models.BadgeSummary].model_validate(
        {"result": [{"id": "B1", "name": "x"}], "total": 7}
    )

    assert page.total == 7
    assert [b.id for b in page.items] == ["B1"]
    assert isinstance(page.items[0], models.BadgeSummary)


def test_page_without_total() -> None:
    page = models.Page[models.BadgeImage].model_validate({"result": []})

    assert page.items == []
    assert page.total is None


def test_application_page_counts() -> None:
    page = models.ApplicationPage.model_validate(
        {"result": [{"id": "A1", "status": "pending"}], "count": {"pending": 1}}
    )

    assert page.counts is not None
    assert page.counts.pending == 1
    assert page.counts.approved == 0


def test_issue_request_payload() -> None:
    request = models.IssueRequest(
        recipient=[models.IssueRecipient(email="a@example.com", name=None)],
        api_consumer_id="my-app",
    )

    assert request.to_payload() == {
        "recipient": [{"email": "a@example.com", "name": None}],
        "api_consumer_id": "my-app",
    }


def test_issue_request_requires_api_consumer_id() -> None:
    with pytest.raises(ValidationError, match="api_consumer_id"):
        models.IssueRequest.model_validate({"recipient": [{"email": "a@x.it", "name": None}]})


@pytest.mark.parametrize(
    "model",
    [
        models.BadgeSummary,
        models.Badge,
        models.BadgeImage,
        models.EventSummary,
        models.Event,
        models.Recipient,
        models.AssertionEvidence,
    ],
)
def test_ids_are_required(model: type[OBFModel]) -> None:
    with pytest.raises(ValidationError, match="id"):
        model.model_validate({"name": "no id"})


@pytest.mark.parametrize(
    ("content_type", "media_type", "extension"),
    [
        ("image/png", "image/png", ".png"),
        ("IMAGE/SVG+XML; charset=utf-8", "image/svg+xml", ".svg"),
        ("image/gif", "image/gif", ""),
        ("", "", ""),
    ],
)
def test_image_file(content_type: str, media_type: str, extension: str) -> None:
    image = models.ImageFile(content=b"x", content_type=content_type)

    assert image.media_type == media_type
    assert image.extension == extension
