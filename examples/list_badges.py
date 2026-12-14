"""List the badges of your organisation, page after page.

Usage:

    OBF_CLIENT_ID=... OBF_CLIENT_SECRET=... uv run examples/list_badges.py
    OBF_CLIENT_ID=... OBF_CLIENT_SECRET=... uv run examples/list_badges.py --drafts

``badges.iter()`` fetches further pages only while you iterate, so it works the
same with ten badges or ten thousand.
"""

from __future__ import annotations

import argparse

from openbadgefactory import Client


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="List your Open Badge Factory badges.")
    parser.add_argument("--drafts", action="store_true", help="list draft badges instead")
    args = parser.parse_args(argv)

    count = 0
    with Client.from_env() as obf:
        for badge in obf.badges.iter(draft=args.drafts):
            created = badge.created_at.date().isoformat() if badge.created_at else "-"
            print(f"{badge.id}  {created}  {badge.name}")
            count += 1

    kind = "draft" if args.drafts else "published"
    print(f"{count} {kind} badge(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
