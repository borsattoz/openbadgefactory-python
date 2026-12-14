# Async

[`AsyncClient`][openbadgefactory.AsyncClient] has the same methods as
`Client`, to be awaited.

```python
import asyncio

from openbadgefactory import AsyncClient


async def main() -> None:
    async with AsyncClient.from_env() as obf:
        print(await obf.ping())

        async for badge in obf.badges.iter():
            print(badge.id, badge.name)


asyncio.run(main())
```

Use `async with`, or `await obf.aclose()` when done.

## Concurrent requests

The async client pays off when you make many independent requests, e.g. one
per badge. Limit how many run at the same time, to be gentle with the API and
avoid rate limiting:

<!-- fmt: off -->
```python
--8<-- "examples/async_list_badges.py:fetch_all"
```
<!-- fmt: on -->

The client is safe to share between tasks: they reuse the same connections and
the same access token, which is fetched only once.
