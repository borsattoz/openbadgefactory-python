# openbadgefactory

[![CI](https://github.com/borsattoz/openbadgefactory-python/actions/workflows/ci.yml/badge.svg)](https://github.com/borsattoz/openbadgefactory-python/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/openbadgefactory)](https://pypi.org/project/openbadgefactory/)
[![Python versions](https://img.shields.io/pypi/pyversions/openbadgefactory)](https://pypi.org/project/openbadgefactory/)
[![License: MIT](https://img.shields.io/pypi/l/openbadgefactory)](https://github.com/borsattoz/openbadgefactory-python/blob/main/LICENSE)
[![Docs](https://img.shields.io/badge/docs-github.io-blue)](https://borsattoz.github.io/openbadgefactory-python/)

An unofficial, typed Python client for the
[Open Badge Factory](https://openbadgefactory.com) REST API (v2).

**Documentation: <https://borsattoz.github.io/openbadgefactory-python/>**

> [!NOTE]
> This project is **not affiliated with or endorsed by** Open Badge Factory Ltd.
> It is an independent client built on the public
> [OpenAPI specification](https://openbadgefactory.com/obf-api-v2/openapi-public.yaml).
> It is in **alpha**: the API of this library may still change between `0.x` releases.

## Features

<!-- --8<-- [start:features] -->
- Sync (`Client`) and async (`AsyncClient`) clients with the same API.
- Fully typed: Pydantic v2 models generated from the official OpenAPI spec, checked with mypy `--strict` and pyright.
- OAuth2 client credentials handled for you: tokens are fetched, cached, shared between threads or tasks, and renewed before they expire.
- Lazy pagination: `iter()` fetches further pages only while you iterate.
- Safe retries: connection errors, `429` and `5xx` responses are retried with exponential backoff and `Retry-After`. Requests that would not be safe to repeat, such as issuing a badge, are never retried once they may have reached the API.
- Input checked before sending: ids, e-mail lists, timezone-aware dates, page sizes.
- A clear exception hierarchy rooted in `OBFError`.
<!-- --8<-- [end:features] -->

## Installation

<!-- --8<-- [start:installation] -->
```bash
pip install openbadgefactory
# or
uv add openbadgefactory
```

Python 3.10 or later is required. Only alpha releases exist for now, and they
are installed by default until a stable release comes out.
<!-- --8<-- [end:installation] -->

## Credentials

You need an API client id and secret, created in Open Badge Factory under
**Admin tools > API** (a PRO subscription is required).

Pass them explicitly:

```python
from openbadgefactory import Client

obf = Client("YOUR_CLIENT_ID", "YOUR_CLIENT_SECRET")
```

or read them from the environment with `Client.from_env()`:

| Variable | Value |
|---|---|
| `OBF_CLIENT_ID` | your API client id |
| `OBF_CLIENT_SECRET` | your API client secret |
| `OBF_BASE_URL` | optional, e.g. `https://factory.cancred.ca` for CanCred Factory |

The constructor never reads the environment: only `from_env()` does.
Keep the secret out of version control, for example in a `.env` file listed in `.gitignore`.

## Quick start

```python
from openbadgefactory import Client

with Client.from_env() as obf:
    print(obf.ping())  # True if the API is reachable and the credentials work

    for summary in obf.badges.iter():
        print(summary.id, summary.name)

    badge = obf.badges.get("BADGE_ID")  # the full badge, with every language
    print(badge.languages, badge.content_for("en"))
```

Use the client as a context manager, or call `close()` when you are done, so its
connections are released.

### Issuing a badge

```python
from openbadgefactory import Client
from openbadgefactory.models import IssueRecipient

with Client.from_env(api_consumer_id="my-app") as obf:
    result = obf.events.issue(
        "BADGE_ID",
        [
            "pippo@topolinia.city",
            IssueRecipient(
                email="paperino@paperopoli.city", name="Paolino Paperino", show_name=True
            ),
        ],
        event_name="Python course, December",
        log_entry={"course_id": 123},
        send_email=False,
    )
    event_id = result.resource_id

    for recipient in obf.events.iter_recipients(event_id=event_id):
        print(recipient.email, recipient.assertion_id)
```

`api_consumer_id` labels the events your application creates, so you can find
them later with `obf.events.iter(api_consumer_id="my-app")`. Set it once on the
client, or per call.

### Async

```python
import asyncio

from openbadgefactory import AsyncClient


async def main() -> None:
    async with AsyncClient.from_env() as obf:
        async for badge in obf.badges.iter():
            print(badge.id, badge.name)


asyncio.run(main())
```

### Errors

Every error raised by the library is an `OBFError`:

```text
OBFError
├── APIConnectionError          the API could not be reached
│   └── APITimeoutError
├── ResponseValidationError     the API answered with something unexpected
└── APIError                    the API answered with an error status
    ├── BadRequestError         400, 409, 422
    ├── AuthenticationError     401, or invalid credentials
    ├── PermissionDeniedError   403
    ├── NotFoundError           404
    ├── RateLimitError          429 (has .retry_after)
    └── ServerError             5xx
```

```python
from openbadgefactory import Client, NotFoundError, OBFError

with Client.from_env() as obf:
    try:
        badge = obf.badges.get("BADGE_ID")
    except NotFoundError:
        print("No such badge")
    except OBFError as error:
        print(f"Open Badge Factory error: {error}")
```

### Timeouts and retries

```python
from openbadgefactory import Client

obf = Client.from_env(
    timeout=10.0,  # seconds, per request (default 30)
    max_retries=3,  # default 2; 0 disables retries
    max_retry_after=30.0,  # wait at most this long for Retry-After (default 60)
)
```

## Supported API

The client targets the OBF public API **v2**, spec version `202608`
(available at runtime as `openbadgefactory.API_SPEC_VERSION`).

| Resource | Methods |
|---|---|
| Connection | `ping` |
| `badges` | `list`, `iter`, `get`, `create`, `update`, `delete`, `images`, `iter_images`, `download_image` |
| `events` | `issue`, `list`, `iter`, `get`, `recipients`, `iter_recipients`, `revoke`, `evidence`, `assertion_evidence`, `add_evidence`, `delete_evidence` |

Earnable badges and applications, client aliases and organisation details are
not wrapped yet: their models are available in `openbadgefactory.models`.

## Examples

Complete, runnable scripts are in [`examples/`](https://github.com/borsattoz/openbadgefactory-python/tree/main/examples).

## Contributing

Bug reports and pull requests are welcome: see
[CONTRIBUTING.md](https://github.com/borsattoz/openbadgefactory-python/blob/main/CONTRIBUTING.md).
To report a security issue, see
[SECURITY.md](https://github.com/borsattoz/openbadgefactory-python/blob/main/SECURITY.md).

## License

[MIT](https://github.com/borsattoz/openbadgefactory-python/blob/main/LICENSE)
