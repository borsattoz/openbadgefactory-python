"""Badge classes of your organisation: ``client.badges``."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .. import exceptions as exc
from .._base import RawBody, RequestSpec
from .._response import parse_model
from ..models import Badge, BadgeImage, BadgeRequest, BadgeSummary, ImageFile, OperationResult, Page
from ._common import MAX_PAGE_SIZE, apaginate, check_id, check_limit, paginate, query

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator

    from .._client import AsyncClient, Client

__all__ = ["AsyncBadges", "Badges"]

#: The image list endpoint accepts at most 100 items per page.
MAX_IMAGE_PAGE_SIZE = 100

#: Media types of a single badge image, as documented by the spec.
IMAGE_MEDIA_TYPES = "image/png, image/svg+xml"


def _image_file(raw: RawBody) -> ImageFile:
    """Wrap a downloaded image, refusing bodies that are not images."""
    image = ImageFile(content=raw.content, content_type=raw.content_type)

    if not image.media_type.startswith("image/") or not image.content:
        raise exc.ResponseValidationError(
            f"Expected an image, got {raw.content_type or 'no content type'!r} "
            f"({len(raw.content)} bytes)",
            body=raw.content[:500],
        )

    return image


class _BadgeSpecs:
    """Request builders shared by ``Badges`` and ``AsyncBadges``."""

    _client_id: str

    def _path(self, *parts: str) -> str:
        return "/".join(("/v2/badge", self._client_id, *parts))

    def _list_spec(
        self, *, draft: bool | None, limit: int, offset: int
    ) -> RequestSpec[Page[BadgeSummary]]:
        if offset < 0:
            raise ValueError(f"offset must be >= 0, got {offset}")

        return RequestSpec(
            "GET",
            self._path(),
            params=query(draft=draft, limit=check_limit(limit), offset=offset),
            parse=lambda body: parse_model(body, Page[BadgeSummary]),
        )

    def _get_spec(self, badge_id: str) -> RequestSpec[Badge]:
        return RequestSpec(
            "GET",
            self._path(check_id(badge_id, "badge_id")),
            parse=lambda body: parse_model(body, Badge),
        )

    def _create_spec(self, badge: BadgeRequest) -> RequestSpec[OperationResult]:
        return RequestSpec(
            "POST",
            self._path(),
            json=badge.to_payload(),
            parse=lambda body: parse_model(body, OperationResult),
        )

    def _update_spec(self, badge_id: str, badge: BadgeRequest) -> RequestSpec[OperationResult]:
        return RequestSpec(
            "PUT",
            self._path(check_id(badge_id, "badge_id")),
            json=badge.to_payload(),
            parse=lambda body: parse_model(body, OperationResult),
        )

    def _delete_spec(self, badge_id: str) -> RequestSpec[OperationResult]:
        return RequestSpec(
            "DELETE",
            self._path(check_id(badge_id, "badge_id")),
            parse=lambda body: parse_model(body, OperationResult),
        )

    def _download_image_spec(self, badge_id: str) -> RequestSpec[ImageFile]:
        return RequestSpec(
            "GET",
            self._path("image", check_id(badge_id, "badge_id")),
            accept=IMAGE_MEDIA_TYPES,
            raw=True,
            parse=_image_file,
        )

    def _images_spec(
        self, *, thumbnail: bool | None, limit: int, offset: int
    ) -> RequestSpec[Page[BadgeImage]]:
        if offset < 0:
            raise ValueError(f"offset must be >= 0, got {offset}")

        return RequestSpec(
            "GET",
            self._path("image"),
            params=query(
                thumbnail=thumbnail,
                limit=check_limit(limit, MAX_IMAGE_PAGE_SIZE),
                offset=offset,
            ),
            parse=lambda body: parse_model(body, Page[BadgeImage]),
        )


class Badges(_BadgeSpecs):
    """Badge classes of your organisation.

    Reached as ``client.badges``; not meant to be created directly.
    """

    def __init__(self, client: Client) -> None:
        self._client = client
        self._client_id = client.client_id

    def list(
        self,
        *,
        draft: bool | None = None,
        limit: int = MAX_PAGE_SIZE,
        offset: int = 0,
    ) -> Page[BadgeSummary]:
        """Return one page of badges, in short form (``name``, but not every language).

        Args:
            draft: Only draft (``True``) or only published (``False``) badges.
                ``None`` leaves the API default, which returns published ones.
            limit: Page size, 1-1000.
            offset: Number of badges to skip.

        """
        return self._client._execute(self._list_spec(draft=draft, limit=limit, offset=offset))

    def iter(
        self, *, draft: bool | None = None, page_size: int = MAX_PAGE_SIZE
    ) -> Iterator[BadgeSummary]:
        """Iterate over every badge, fetching further pages only when needed."""
        check_limit(page_size)

        return paginate(
            lambda limit, offset: self.list(draft=draft, limit=limit, offset=offset), page_size
        )

    def get(self, badge_id: str) -> Badge:
        """Fetch a single badge, with its content in every language."""
        return self._client._execute(self._get_spec(badge_id))

    def create(self, badge: BadgeRequest) -> OperationResult:
        """Create a badge; the new id is in ``resource_id`` of the result."""
        return self._client._execute(self._create_spec(badge))

    def update(self, badge_id: str, badge: BadgeRequest) -> OperationResult:
        """Replace the content of a badge you own (shared badges cannot be changed)."""
        return self._client._execute(self._update_spec(badge_id, badge))

    def delete(self, badge_id: str) -> OperationResult:
        """Delete a badge."""
        return self._client._execute(self._delete_spec(badge_id))

    def images(
        self,
        *,
        thumbnail: bool | None = None,
        limit: int = MAX_IMAGE_PAGE_SIZE,
        offset: int = 0,
    ) -> Page[BadgeImage]:
        """Return one page of badge images; cache them, as the API recommends.

        Args:
            thumbnail: ``True`` (API default) for 100x100 px PNG thumbnails,
                ``False`` for the full images.
            limit: Page size, 1-100.
            offset: Number of images to skip.

        """
        return self._client._execute(
            self._images_spec(thumbnail=thumbnail, limit=limit, offset=offset)
        )

    def download_image(self, badge_id: str) -> ImageFile:
        """Download the unbaked image of one badge (PNG or SVG)."""
        return self._client._execute(self._download_image_spec(badge_id))

    def iter_images(
        self, *, thumbnail: bool | None = None, page_size: int = MAX_IMAGE_PAGE_SIZE
    ) -> Iterator[BadgeImage]:
        """Iterate over every badge image, fetching further pages only when needed."""
        check_limit(page_size, MAX_IMAGE_PAGE_SIZE)

        return paginate(
            lambda limit, offset: self.images(thumbnail=thumbnail, limit=limit, offset=offset),
            page_size,
        )


class AsyncBadges(_BadgeSpecs):
    """Badge classes of your organisation (async): ``client.badges``.

    Same methods as [`Badges`][openbadgefactory.resources.Badges], to be awaited.
    """

    def __init__(self, client: AsyncClient) -> None:
        self._client = client
        self._client_id = client.client_id

    async def list(
        self, *, draft: bool | None = None, limit: int = MAX_PAGE_SIZE, offset: int = 0
    ) -> Page[BadgeSummary]:
        """Return one page of badges.

        See [`Badges.list`][openbadgefactory.resources.Badges.list].
        """
        return await self._client._execute(self._list_spec(draft=draft, limit=limit, offset=offset))

    def iter(
        self, *, draft: bool | None = None, page_size: int = MAX_PAGE_SIZE
    ) -> AsyncIterator[BadgeSummary]:
        """Iterate over every badge: ``async for badge in client.badges.iter(): ...``."""
        check_limit(page_size)

        return apaginate(
            lambda limit, offset: self.list(draft=draft, limit=limit, offset=offset),
            page_size,
        )

    async def get(self, badge_id: str) -> Badge:
        """Fetch a single badge; see [`Badges.get`][openbadgefactory.resources.Badges.get]."""
        return await self._client._execute(self._get_spec(badge_id))

    async def create(self, badge: BadgeRequest) -> OperationResult:
        """Create a badge; see [`Badges.create`][openbadgefactory.resources.Badges.create]."""
        return await self._client._execute(self._create_spec(badge))

    async def update(self, badge_id: str, badge: BadgeRequest) -> OperationResult:
        """Replace the content of a badge.

        See [`Badges.update`][openbadgefactory.resources.Badges.update].
        """
        return await self._client._execute(self._update_spec(badge_id, badge))

    async def delete(self, badge_id: str) -> OperationResult:
        """Delete a badge; see [`Badges.delete`][openbadgefactory.resources.Badges.delete]."""
        return await self._client._execute(self._delete_spec(badge_id))

    async def images(
        self,
        *,
        thumbnail: bool | None = None,
        limit: int = MAX_IMAGE_PAGE_SIZE,
        offset: int = 0,
    ) -> Page[BadgeImage]:
        """Return one page of badge images.

        See [`Badges.images`][openbadgefactory.resources.Badges.images].
        """
        return await self._client._execute(
            self._images_spec(thumbnail=thumbnail, limit=limit, offset=offset)
        )

    async def download_image(self, badge_id: str) -> ImageFile:
        """Download the image of one badge.

        See [`Badges.download_image`][openbadgefactory.resources.Badges.download_image].
        """
        return await self._client._execute(self._download_image_spec(badge_id))

    def iter_images(
        self, *, thumbnail: bool | None = None, page_size: int = MAX_IMAGE_PAGE_SIZE
    ) -> AsyncIterator[BadgeImage]:
        """Iterate over every badge image: ``async for image in client.badges.iter_images()``."""
        check_limit(page_size, MAX_IMAGE_PAGE_SIZE)

        return apaginate(
            lambda limit, offset: self.images(thumbnail=thumbnail, limit=limit, offset=offset),
            page_size,
        )
