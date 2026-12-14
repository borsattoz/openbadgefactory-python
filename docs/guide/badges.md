# Badges

`obf.badges` gives access to the badge classes of your organisation.
Reference: [`Badges`][openbadgefactory.resources.Badges].

## List badges

[`iter()`][openbadgefactory.resources.Badges.iter] goes through every badge,
fetching further pages only while you iterate:

```python
for badge in obf.badges.iter():
    print(badge.id, badge.name)
```

Pass `draft=True` for draft badges only, `draft=False` for published ones.
The items are [`BadgeSummary`][openbadgefactory.models.BadgeSummary] objects:
they have the `name` and `description` in the primary language, but not the
content in every language. For one page at a time, see
[Pagination](pagination.md).

## Get a badge

[`get()`][openbadgefactory.resources.Badges.get] returns the full
[`Badge`][openbadgefactory.models.Badge], with its content in every language:

```python
badge = obf.badges.get("BADGE_ID")

print(badge.name)  # in the primary language
print(badge.languages)  # e.g. ["en", "it"]

content = badge.content_for("it")  # Italian, else the primary language
if content:
    print(content.name, content.description, content.criteria)
```

Times are Unix timestamps in the API (`ctime`, `mtime`); the models also offer
them as timezone-aware datetimes: `badge.created_at`, `badge.modified_at`.

## Download images

[`download_image()`][openbadgefactory.resources.Badges.download_image] returns
an [`ImageFile`][openbadgefactory.models.ImageFile] with the bytes and their
type (PNG or SVG):

```python
from pathlib import Path

image = obf.badges.download_image("BADGE_ID")
Path(f"badge{image.extension}").write_bytes(image.content)
```

To get many images, [`iter_images()`][openbadgefactory.resources.Badges.iter_images]
lists them in pages of up to 100, as small thumbnails by default
(`thumbnail=False` for full size). The API recommends caching images rather
than downloading them every time.

## Create, update and delete

Badges are created and replaced with a
[`BadgeRequest`][openbadgefactory.models.BadgeRequest]; the image must be a PNG
as a base64 data URL:

```python
import base64
from pathlib import Path

from openbadgefactory.models import BadgeContent, BadgeRequest

png = base64.b64encode(Path("badge.png").read_bytes()).decode()

result = obf.badges.create(
    BadgeRequest(
        image=f"data:image/png;base64,{png}",
        primary_language="en",
        content=[
            BadgeContent(
                language="en",
                name="Python basics",
                description="Knows the basics of Python.",
                criteria="Completed the *Python basics* course.",
            )
        ],
        draft=True,
    )
)
badge_id = result.resource_id
```

[`update()`][openbadgefactory.resources.Badges.update] replaces the content of a
badge you own (shared badges can be issued but not changed), and
[`delete()`][openbadgefactory.resources.Badges.delete] removes it. All three
return an [`OperationResult`][openbadgefactory.models.OperationResult].
