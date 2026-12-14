# Examples

Complete scripts, also found in the
[`examples/`](https://github.com/borsattoz/openbadgefactory-python/tree/main/examples)
folder of the repository. They read the credentials from the environment
(see [Getting started](getting-started.md#create-a-client)); run them from a
clone of the repository with:

```bash
uv run --env-file .env examples/ping.py
```

The test suite runs every example against a simulated API, so they always work
with the current version of the library.

## Check the connection

Checks that the API is reachable and the credentials work, and shows how to
handle errors.

<!-- fmt: off -->
```python title="examples/ping.py"
--8<-- "examples/ping.py"
```
<!-- fmt: on -->

## List badges

Iterates over every badge; `--drafts` lists draft badges instead.

<!-- fmt: off -->
```python title="examples/list_badges.py"
--8<-- "examples/list_badges.py"
```
<!-- fmt: on -->

## Download badge images

Saves the image of every badge, as PNG or SVG, into a folder.

<!-- fmt: off -->
```python title="examples/download_badge_images.py"
--8<-- "examples/download_badge_images.py"
```
<!-- fmt: on -->

## Fetch badges concurrently

Uses [`AsyncClient`](guide/async.md) to fetch the full details of every badge,
a few requests at a time.

<!-- fmt: off -->
```python title="examples/async_list_badges.py"
--8<-- "examples/async_list_badges.py"
```
<!-- fmt: on -->

## Issue a badge

!!! warning

    This script issues real badges, and e-mails the recipients, when run with
    `--yes`. Without it, it only shows what it would do.

<!-- fmt: off -->
```python title="examples/issue_badge.py"
--8<-- "examples/issue_badge.py"
```
<!-- fmt: on -->
