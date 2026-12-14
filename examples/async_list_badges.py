"""List badges with the async client, fetching their details concurrently.

Usage:

    OBF_CLIENT_ID=... OBF_CLIENT_SECRET=... uv run examples/async_list_badges.py

The list only has each badge's name; the full badge (every language) needs one
request per badge. With :class:`~openbadgefactory.AsyncClient` those requests run
concurrently, a few at a time.
"""

from __future__ import annotations

import asyncio

from openbadgefactory import AsyncClient, Badge

#: How many badge requests may run at the same time.
CONCURRENCY = 5


# --8<-- [start:fetch_all]
async def fetch_all() -> list[Badge]:
    async with AsyncClient.from_env() as obf:
        ids = [badge.id async for badge in obf.badges.iter()]
        limit = asyncio.Semaphore(CONCURRENCY)

        async def fetch(badge_id: str) -> Badge:
            async with limit:
                return await obf.badges.get(badge_id)

        return await asyncio.gather(*(fetch(badge_id) for badge_id in ids))


# --8<-- [end:fetch_all]


def main() -> int:
    for badge in asyncio.run(fetch_all()):
        languages = ", ".join(badge.languages) or "-"
        print(f"{badge.id}  [{languages}]  {badge.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
