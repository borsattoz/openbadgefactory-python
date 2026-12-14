"""Issue a badge to one or more people: a dry run unless you pass ``--yes``.

Usage:

    uv run examples/issue_badge.py BADGE_ID ada@example.com alan@example.com
    uv run examples/issue_badge.py BADGE_ID ada@example.com --yes --no-email

Without ``--yes`` it only shows what would be issued: issuing is real and sends
e-mails to the recipients. Every badge issued here is labelled with the
``api_consumer_id`` "openbadgefactory-examples", so you can find them later with
``client.events.list(api_consumer_id="openbadgefactory-examples")``.
"""

from __future__ import annotations

import argparse

from openbadgefactory import Client, OBFError

API_CONSUMER_ID = "openbadgefactory-examples"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Issue an Open Badge Factory badge.")
    parser.add_argument("badge_id", help="the badge to issue")
    parser.add_argument("emails", nargs="+", help="recipients' e-mail addresses")
    parser.add_argument("--yes", action="store_true", help="really issue the badge")
    parser.add_argument("--no-email", action="store_true", help="do not notify recipients")
    args = parser.parse_args(argv)

    with Client.from_env(api_consumer_id=API_CONSUMER_ID) as obf:
        try:
            badge = obf.badges.get(args.badge_id)
            print(f"Badge: {badge.name} ({badge.id})")
            print(f"Recipients: {', '.join(args.emails)}")
            if not args.yes:
                print("Dry run: nothing issued. Add --yes to issue the badge.")
                return 0

            result = obf.events.issue(badge.id, args.emails, send_email=not args.no_email)
        except OBFError as error:
            print(f"Failed: {error}")
            return 1

    print(f"Issued: event {result.resource_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
