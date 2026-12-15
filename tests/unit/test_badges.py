from __future__ import annotations

import json
from typing import TYPE_CHECKING

import httpx
import pytest

from openbadgefactory import exceptions as exc
from openbadgefactory import models
from openbadgefactory.resources._common import check_id

if TYPE_CHECKING:
    import respx

    from openbadgefactory import AsyncClient, Client

BADGES = "/v2/badge/ORG123"
CONTENT = {"language": "en", "name": "Python", "description": "d", "criteria": "c"}
IMAGE = "data:image/png;base64,iVBORw0KGgo="
PNG = b"\x89PNG\r\n\x1a\n fake image"
SVG = b'<svg xmlns="http://www.w3.org/2000/svg"/>'


def summary(badge_id: str) -> dict[str, object]:
    return {"id": badge_id, "name": f"Badge {badge_id}", "draft": False}


def page(*ids: str, total: int | None = None) -> httpx.Response:
    body: dict[str, object] = {"result": [summary(i) for i in ids]}

    if total is not None:
        body["total"] = total

    return httpx.Response(200, json=body)


def badge_request() -> models.BadgeRequest:
    return models.BadgeRequest(
        primary_language="en",
        content=[models.BadgeContent.model_validate(CONTENT)],
        image=IMAGE,
    )


def test_list(client: Client, api: respx.MockRouter) -> None:
    route = api.get(BADGES).mock(return_value=page("B1", "B2", total=2))

    result = client.badges.list()

    assert [b.id for b in result.items] == ["B1", "B2"]
    assert all(isinstance(b, models.BadgeSummary) for b in result.items)
    assert result.total == 2
    # draft is left to the API default when not given
    assert dict(route.calls.last.request.url.params) == {"limit": "1000", "offset": "0"}


def test_list_parameters(client: Client, api: respx.MockRouter) -> None:
    route = api.get(BADGES).mock(return_value=page())

    client.badges.list(draft=True, limit=10, offset=20)

    params = route.calls.last.request.url.params

    assert dict(params) == {"draft": "true", "limit": "10", "offset": "20"}


@pytest.mark.parametrize("limit", [0, 1001])
def test_list_rejects_invalid_limit(client: Client, limit: int) -> None:
    with pytest.raises(ValueError, match="limit must be between 1 and 1000"):
        client.badges.list(limit=limit)


def test_list_rejects_negative_offset(client: Client) -> None:
    with pytest.raises(ValueError, match="offset"):
        client.badges.list(offset=-1)


def test_iter_follows_total(client: Client, api: respx.MockRouter) -> None:
    route = api.get(BADGES).mock(
        side_effect=[page("B1", "B2", total=5), page("B3", "B4", total=5), page("B5", total=5)],
    )

    ids = [b.id for b in client.badges.iter(page_size=2)]

    assert ids == ["B1", "B2", "B3", "B4", "B5"]

    offsets = [call.request.url.params["offset"] for call in route.calls]

    assert offsets == ["0", "2", "4"]


def test_iter_stops_on_exact_total_without_an_extra_call(
    client: Client, api: respx.MockRouter
) -> None:
    route = api.get(BADGES).mock(side_effect=[page("B1", "B2", total=4), page("B3", "B4", total=4)])

    assert len(list(client.badges.iter(page_size=2))) == 4
    assert route.call_count == 2


def test_iter_stops_on_short_page_without_total(client: Client, api: respx.MockRouter) -> None:
    route = api.get(BADGES).mock(side_effect=[page("B1", "B2"), page("B3")])

    assert [b.id for b in client.badges.iter(page_size=2)] == ["B1", "B2", "B3"]
    assert route.call_count == 2


def test_iter_empty(client: Client, api: respx.MockRouter) -> None:
    api.get(BADGES).mock(return_value=page(total=0))

    assert list(client.badges.iter()) == []


def test_iter_is_lazy(client: Client, api: respx.MockRouter) -> None:
    route = api.get(BADGES).mock(side_effect=[page("B1", "B2", total=10), page("B3", "B4")])

    first = next(client.badges.iter(page_size=2))

    assert first.id == "B1"
    assert route.call_count == 1  # the second page was never needed


def test_iter_rejects_invalid_page_size(client: Client) -> None:
    with pytest.raises(ValueError, match="limit"):
        client.badges.iter(page_size=0)


def test_get(client: Client, api: respx.MockRouter) -> None:
    api.get(f"{BADGES}/B1").mock(
        return_value=httpx.Response(
            200, json={"id": "B1", "primary_language": "en", "content": [CONTENT]}
        )
    )

    badge = client.badges.get("B1")

    assert isinstance(badge, models.Badge)
    assert badge.name == "Python"


def test_create(client: Client, api: respx.MockRouter) -> None:
    route = api.post(BADGES).mock(
        return_value=httpx.Response(200, json={"success": True, "resource_id": "NEW1"})
    )

    result = client.badges.create(badge_request())

    assert result.resource_id == "NEW1"
    assert json.loads(route.calls.last.request.content) == {
        "primary_language": "en",
        "content": [CONTENT],
        "image": IMAGE,
    }


def test_update(client: Client, api: respx.MockRouter) -> None:
    route = api.put(f"{BADGES}/B1").mock(return_value=httpx.Response(200, json={"count": 1}))

    result = client.badges.update("B1", badge_request())

    assert result.count == 1
    assert json.loads(route.calls.last.request.content)["primary_language"] == "en"


def test_update_a_badge_read_from_the_api(client: Client, api: respx.MockRouter) -> None:
    stored = {
        "id": "B1",
        "image": IMAGE,
        "primary_language": "en",
        "content": [CONTENT],
        "category": ["python"],
        "expires": 0,
        "draft": False,
        "ctime": 1700000000,
    }
    api.get(f"{BADGES}/B1").mock(return_value=httpx.Response(200, json=stored))
    route = api.put(f"{BADGES}/B1").mock(
        return_value=httpx.Response(200, json={"success": True, "resource_id": "B1"})
    )

    badge = client.badges.get("B1")
    client.badges.update(badge.id, badge.to_request(category=["python", "beginners"]))

    sent = json.loads(route.calls.last.request.content)
    expected = {k: v for k, v in stored.items() if k not in {"id", "ctime"}}
    assert sent == {**expected, "category": ["python", "beginners"]}


def test_delete(client: Client, api: respx.MockRouter) -> None:
    route = api.delete(f"{BADGES}/B1").mock(
        return_value=httpx.Response(200, json={"success": True})
    )

    assert client.badges.delete("B1").success is True
    assert route.called


@pytest.mark.parametrize("bad_id", ["", "../ORG999", "B 1", "B/1", "a" * 101])
def test_ids_are_checked_before_any_request(
    client: Client, api: respx.MockRouter, bad_id: str
) -> None:
    with pytest.raises(ValueError, match="Invalid badge_id"):
        client.badges.get(bad_id)

    with pytest.raises(ValueError, match="Invalid badge_id"):
        client.badges.delete(bad_id)

    assert not api["token"].called  # nothing was sent


def test_check_id_rejects_non_strings() -> None:
    with pytest.raises(ValueError, match="Invalid badge_id"):
        check_id(123, "badge_id")  # type: ignore[arg-type]


def test_images(client: Client, api: respx.MockRouter) -> None:
    route = api.get(f"{BADGES}/image").mock(
        return_value=httpx.Response(200, json={"result": [{"id": "B1", "image": IMAGE}]})
    )

    result = client.badges.images(thumbnail=False)

    assert isinstance(result.items[0], models.BadgeImage)
    assert result.total is None  # this endpoint sends no total

    params = route.calls.last.request.url.params

    assert dict(params) == {"thumbnail": "false", "limit": "100", "offset": "0"}


def test_images_limit_is_100(client: Client) -> None:
    with pytest.raises(ValueError, match="between 1 and 100"):
        client.badges.images(limit=101)

    with pytest.raises(ValueError, match="between 1 and 100"):
        client.badges.iter_images(page_size=101)


def test_images_reject_negative_offset(client: Client) -> None:
    with pytest.raises(ValueError, match="offset"):
        client.badges.images(offset=-1)


def test_iter_images(client: Client, api: respx.MockRouter) -> None:
    images = [{"id": f"B{i}", "image": IMAGE} for i in range(3)]

    api.get(f"{BADGES}/image").mock(
        side_effect=[
            httpx.Response(200, json={"result": images[:2]}),
            httpx.Response(200, json={"result": images[2:]}),
        ]
    )

    assert [i.id for i in client.badges.iter_images(page_size=2)] == ["B0", "B1", "B2"]


def test_download_image_png(client: Client, api: respx.MockRouter) -> None:
    route = api.get(f"{BADGES}/image/B1").mock(
        return_value=httpx.Response(200, content=PNG, headers={"Content-Type": "image/png"}),
    )

    image = client.badges.download_image("B1")

    assert image.content == PNG  # bytes untouched, not decoded as text
    assert image.media_type == "image/png"
    assert image.extension == ".png"
    assert route.calls.last.request.headers["Accept"] == "image/png, image/svg+xml"


def test_download_image_svg(client: Client, api: respx.MockRouter) -> None:
    api.get(f"{BADGES}/image/B1").mock(
        return_value=httpx.Response(
            200, content=SVG, headers={"Content-Type": "image/svg+xml; charset=utf-8"}
        )
    )

    image = client.badges.download_image("B1")

    assert image.media_type == "image/svg+xml"
    assert image.extension == ".svg"


@pytest.mark.parametrize(
    ("content", "content_type"),
    [
        (b'{"success": false}', "application/json"),
        (b"<html>login</html>", "text/html"),
        (b"", "image/png"),
        (PNG, ""),
    ],
)
def test_download_image_rejects_non_images(
    client: Client, api: respx.MockRouter, content: bytes, content_type: str
) -> None:
    headers = {"Content-Type": content_type} if content_type else {}
    api.get(f"{BADGES}/image/B1").mock(
        return_value=httpx.Response(200, content=content, headers=headers)
    )

    with pytest.raises(exc.ResponseValidationError, match="Expected an image") as info:
        client.badges.download_image("B1")

    assert info.value.body == content


def test_download_image_errors_are_still_api_errors(client: Client, api: respx.MockRouter) -> None:
    api.get(f"{BADGES}/image/B1").mock(
        return_value=httpx.Response(404, json={"message": "No such badge"})
    )

    with pytest.raises(exc.NotFoundError, match="No such badge"):
        client.badges.download_image("B1")


def test_download_image_checks_the_id(client: Client) -> None:
    with pytest.raises(ValueError, match="Invalid badge_id"):
        client.badges.download_image("../B1")


async def test_async_crud(aclient: AsyncClient, api: respx.MockRouter) -> None:
    ok = httpx.Response(200, json={"success": True, "resource_id": "B1"})
    api.get(BADGES).mock(return_value=page("B1", total=1))
    api.get(f"{BADGES}/B1").mock(return_value=httpx.Response(200, json={"id": "B1"}))
    api.post(BADGES).mock(return_value=ok)
    api.put(f"{BADGES}/B1").mock(return_value=ok)
    api.delete(f"{BADGES}/B1").mock(return_value=ok)
    api.get(f"{BADGES}/image").mock(return_value=httpx.Response(200, json={"result": []}))

    assert (await aclient.badges.list()).total == 1
    assert (await aclient.badges.get("B1")).id == "B1"
    assert (await aclient.badges.create(badge_request())).resource_id == "B1"
    assert (await aclient.badges.update("B1", badge_request())).success is True
    assert (await aclient.badges.delete("B1")).success is True
    assert (await aclient.badges.images()).items == []


async def test_async_iter(aclient: AsyncClient, api: respx.MockRouter) -> None:
    api.get(BADGES).mock(side_effect=[page("B1", "B2", total=3), page("B3", total=3)])
    api.get(f"{BADGES}/image").mock(
        return_value=httpx.Response(200, json={"result": [{"id": "B1", "image": IMAGE}]})
    )

    ids = [badge.id async for badge in aclient.badges.iter(page_size=2)]
    images = [image.id async for image in aclient.badges.iter_images()]

    assert ids == ["B1", "B2", "B3"]
    assert images == ["B1"]


async def test_async_download_image(aclient: AsyncClient, api: respx.MockRouter) -> None:
    api.get(f"{BADGES}/image/B1").mock(
        return_value=httpx.Response(200, content=PNG, headers={"Content-Type": "image/png"})
    )

    image = await aclient.badges.download_image("B1")

    assert image.content == PNG
