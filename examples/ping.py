"""Check that the API is reachable and your credentials work.

Run it with your organisation id and API secret (Admin tools > API)::

    OBF_CLIENT_ID=... OBF_CLIENT_SECRET=... uv run examples/ping.py

Set ``OBF_BASE_URL=https://factory.cancred.ca`` to use CanCred Factory.
"""

from __future__ import annotations

from openbadgefactory import Client, OBFError


def main() -> int:
    try:
        with Client.from_env() as obf:
            ok = obf.ping()
    except OBFError as error:
        print(f"Connection failed: {error}")
        return 1

    if not ok:
        print("The API answered, but reported a failure")
        return 1
    print(f"Connected to {obf.base_url} as {obf.client_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
