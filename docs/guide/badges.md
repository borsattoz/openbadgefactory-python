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

[`delete()`][openbadgefactory.resources.Badges.delete] removes a badge. Both
return an [`OperationResult`][openbadgefactory.models.OperationResult], like
`update()` below.

## Change a badge

[`update()`][openbadgefactory.resources.Badges.update] **replaces the whole
badge**: the API has no partial update, so a field left out of the request is
reset (an omitted `draft`, for instance, turns a published badge back into a
draft). To change only some fields, read the badge and build the request with
[`to_request()`][openbadgefactory.models.Badge.to_request], which copies every
field and applies your changes:

```python
badge = obf.badges.get("BADGE_ID")

obf.badges.update(badge.id, badge.to_request(draft=False))  # publish a draft
```

The changes are validated before anything is sent, and are type-checked by
your editor ([`BadgeChanges`][openbadgefactory.models.BadgeChanges] lists them).
`to_request()` refuses, with a `ValueError`, when the update could lose
something: if the API did not send a field the request must keep, or if the
image is an SVG, which the API does not accept in updates. Pass that field in
the changes to go on, e.g. `to_request(image="data:image/png;base64,...")`.

Only badges you own can be changed: shared badges can be issued but not
updated. If someone edits the badge on the website between your `get()` and
your `update()`, their change is overwritten, so read the badge right before
updating it.

## Categories and tags

Badges have two kinds of labels:

- **categories** (`badge.category`) belong to the badge, the same in every
  language;
- **tags** (`tag`) belong to the content of each language:
  `badge.content_for("en").tag`.

The API has no endpoint to list categories, and cannot filter badges by
category, so filter them in Python:

```python
python_badges = [b for b in obf.badges.iter() if "python" in (b.category or [])]

categories = sorted({c for b in obf.badges.iter() for c in (b.category or [])})
```

Both read every badge: on a large organisation, read them once and reuse the
list. To add a category to a badge:

```python
badge = obf.badges.get("BADGE_ID")
obf.badges.update(
    badge.id,
    badge.to_request(category=[*(badge.category or []), "python"]),
)
```
