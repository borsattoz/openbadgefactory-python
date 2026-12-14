# Errors and retries

## One base class

Every error raised by the library is an
[`OBFError`][openbadgefactory.exceptions.OBFError]; errors from `httpx` or
`pydantic` never leak out (they are kept as `__cause__` for debugging).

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
    ├── RateLimitError          429
    └── ServerError             5xx
```

Catch the specific errors you can handle, and `OBFError` for the rest:

```python
from openbadgefactory import NotFoundError, OBFError

try:
    badge = obf.badges.get("BADGE_ID")
except NotFoundError:
    print("No such badge")
except OBFError as error:
    print(f"Open Badge Factory error: {error}")
```

[`APIError`][openbadgefactory.exceptions.APIError] carries the details of the
API's answer: `status_code`, `message`, and the raw `body`.

Invalid arguments are refused **before** anything is sent, with a `ValueError`
(or a Pydantic `ValidationError` for models): an id with forbidden characters,
an empty recipient list, a single string where a list of e-mails is expected,
a `datetime` without a timezone, a page size out of range.

## Automatic retries

Temporary failures are retried, by default up to 2 times:

| Failure | Retried? |
|---|---|
| Connection failed before the request was sent | Always |
| Timeout or dropped connection after sending, `5xx` | Only for requests that are safe to repeat (reads, updates, deletes) |
| `429 Too Many Requests` | Always, after the `Retry-After` the API asks for |
| Other `4xx` | Never: retrying would fail again |

Between attempts the client waits with exponential backoff and random jitter:
about 1 second, then 2, then 4, up to 8. A `Retry-After` from the API is honoured exactly; if
it is longer than `max_retry_after` (60 s by default), the
[`RateLimitError`][openbadgefactory.exceptions.RateLimitError] is raised at
once instead of blocking your program, with the wait in `retry_after`.

Issuing a badge and adding evidence are **never repeated** once they may have
reached the API: a retry could issue the badge twice. If such a call fails with
a connection error, check whether it went through (e.g. with `events.list()`)
before trying again.

Change the limits when creating the client; see [Configuration](configuration.md).
