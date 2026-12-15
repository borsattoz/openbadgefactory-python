from __future__ import annotations

import re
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


# BadgeChanges is a TypedDict for keyword arguments, not a model.
@pytest.mark.parametrize("name", sorted(set(models.__all__) - {"BadgeChanges"}))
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


PNG_IMAGE = "data:image/png;base64,iVBORw0KGgo="
FULL_BADGE = {
    "id": "B1",
    "category": ["python"],
    "image": PNG_IMAGE,
    "primary_language": "en",
    "content": [{**CONTENT_EN, "tag": ["coding"]}, CONTENT_IT],
    "creator": None,
    "intent": "For the Python course",
    "client_alias_id": ["ALIAS1"],
    "email_message": {"subject": "Your badge", "body": "Well done"},
    "expires": 12,
    "draft": False,
    "ctime": 1700000000,
    "mtime": 1700000100,
}


def full_badge(**fields: object) -> models.Badge:
    return models.Badge.model_validate({**FULL_BADGE, **fields})


def test_to_request_copies_every_request_field() -> None:
    request = full_badge().to_request()

    assert isinstance(request, models.BadgeRequest)
    payload = request.to_payload()
    expected = {k: v for k, v in FULL_BADGE.items() if k in models.BadgeRequest.model_fields}
    assert payload == expected
    # read-only fields are not sent
    assert not {"id", "creator", "ctime", "mtime"} & payload.keys()


def test_to_request_applies_changes() -> None:
    badge = full_badge()

    payload = badge.to_request(category=["python", "beginners"], draft=True).to_payload()

    assert payload["category"] == ["python", "beginners"]
    assert payload["draft"] is True
    assert payload["content"] == FULL_BADGE["content"]  # everything else is kept
    assert badge.category == ["python"]  # the badge itself is unchanged


def test_to_request_accepts_models_as_changes() -> None:
    content = models.BadgeContent.model_validate(CONTENT_IT)

    request = full_badge().to_request(content=[content], primary_language="it")

    assert request.to_payload()["content"] == [CONTENT_IT]


def test_to_request_validates_changes() -> None:
    with pytest.raises(ValidationError):
        full_badge().to_request(expires=-1)
    with pytest.raises(ValidationError):
        full_badge().to_request(content=[])


def test_to_request_rejects_unknown_fields() -> None:
    with pytest.raises(TypeError, match="ctime, name"):
        full_badge().to_request(name="x", ctime=1)  # type: ignore[call-arg]


def test_to_request_can_clear_optional_fields() -> None:
    payload = full_badge().to_request(intent=None, category=None).to_payload()

    assert payload["intent"] is None
    assert payload["category"] is None


def test_to_request_leaves_out_fields_the_api_did_not_send() -> None:
    badge = models.Badge.model_validate(
        {k: v for k, v in FULL_BADGE.items() if k not in {"intent", "email_message"}}
    )

    payload = badge.to_request().to_payload()

    assert "intent" not in payload
    assert "email_message" not in payload


@pytest.mark.parametrize("field", ["draft", "expires", "image", "primary_language", "content"])
def test_to_request_refuses_to_reset_fields_the_api_did_not_send(field: str) -> None:
    # Badge.draft defaults to True: a missing field must not look like a value.
    badge = models.Badge.model_validate({k: v for k, v in FULL_BADGE.items() if k != field})

    with pytest.raises(ValueError, match=f"without {field}"):
        badge.to_request()


def test_to_request_takes_a_missing_field_from_the_changes() -> None:
    badge = models.Badge.model_validate({k: v for k, v in FULL_BADGE.items() if k != "draft"})

    assert badge.to_request(draft=False).draft is False


@pytest.mark.parametrize(
    ("image", "kind"),
    [("data:image/svg+xml;base64,PHN2Zy8+", "data:image/svg+xml"), (None, "NoneType")],
)
def test_to_request_needs_a_png_image(image: str | None, kind: str) -> None:
    badge = full_badge(image=image)

    with pytest.raises(ValueError, match=re.escape(f"PNG image, this one is '{kind}'")):
        badge.to_request()

    assert badge.to_request(image=PNG_IMAGE).image == PNG_IMAGE


ALIGNMENT = {"targetName": "A", "targetUrl": "https://a.example", "targetDescription": "d"}


def test_to_request_drops_fields_unknown_to_the_spec() -> None:
    badge = full_badge(
        unknown_top="x",
        content=[{**CONTENT_EN, "unknown_nested": 1, "alignment": [{**ALIGNMENT, "extra": 2}]}],
        email_message={"subject": "s", "unknown_mail": True},
    )
    assert badge.model_extra == {"unknown_top": "x"}

    payload = badge.to_request().to_payload()

    assert "unknown_top" not in payload
    assert payload["content"] == [{**CONTENT_EN, "alignment": [ALIGNMENT]}]
    assert payload["email_message"] == {"subject": "s"}
