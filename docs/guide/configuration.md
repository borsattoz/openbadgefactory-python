# Configuration

Every option is an argument of [`Client`][openbadgefactory.Client] (and
`AsyncClient`, `from_env()`):

```python
from openbadgefactory import Client

obf = Client.from_env(
    base_url="https://openbadgefactory.com",
    timeout=10.0,
    max_retries=3,
    max_retry_after=30.0,
    user_agent="my-app/1.2 (it@example.com)",
    api_consumer_id="my-app",
)
```

| Option | Default | Meaning |
|---|---|---|
| `base_url` | `https://openbadgefactory.com` | Another Open Badge Factory host, e.g. `https://factory.cancred.ca` |
| `timeout` | `30.0` | Seconds for each HTTP request |
| `max_retries` | `2` | Retries after a failed attempt; `0` disables them |
| `max_retry_after` | `60.0` | Longest `Retry-After` the client waits for by itself |
| `user_agent` | `openbadgefactory-python/<version> (obf-api-spec/<spec>)` | Identifies your application to Open Badge Factory |
| `api_consumer_id` | none | Label stored with the badges you issue; see [Issuing badges](issuing.md#label-your-application-api_consumer_id) |
| `http_client` | a new one | Your own `httpx.Client` / `httpx.AsyncClient` |

## Your own HTTP client

For proxies, custom certificates or extra event hooks, pass an
[httpx](https://www.python-httpx.org/) client. You stay responsible for closing
it: the library only closes the clients it created.

```python
import httpx

from openbadgefactory import Client

with httpx.Client(proxy="http://proxy.example.com:3128") as http:
    obf = Client.from_env(http_client=http)
    obf.ping()
```

## Logging

The library uses `httpx`, which logs each request on the `httpx` logger at
`INFO` level:

```python
import logging

logging.basicConfig(level=logging.INFO)
```

Credentials are sent in the body of the token request and the access token in
the `Authorization` header: neither appears in these logs.
