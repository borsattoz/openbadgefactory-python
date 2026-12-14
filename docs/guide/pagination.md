# Pagination

List endpoints return results in pages. Every list has two forms.

## `iter()`: every item, lazily

```python
for badge in obf.badges.iter():
    ...
```

`iter()`, `iter_images()` and `iter_recipients()` fetch the next page only
when you reach the end of the current one, and stop at the last page. Breaking
out of the loop early fetches nothing more. Use `page_size` to change how many
items each request asks for (up to 1000; 100 for images).

To get everything in a list: `badges = list(obf.badges.iter())`.

## `list()`: one page

```python
page = obf.badges.list(limit=50, offset=100)

print(page.total)  # items across all pages, when the API sends it
for badge in page.items:
    ...
```

Each call returns a [`Page`][openbadgefactory.models.Page] with `items` and
`total`. Use it when you show results a page at a time, or need `total`.
`limit` is checked before sending: it must be between 1 and 1000 (100 for
`images()`).
