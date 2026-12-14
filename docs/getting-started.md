# Getting started

## Credentials

The API uses OAuth2 client credentials. Create them in Open Badge Factory under
**Admin tools > API**: you get a *client id* (your organisation id) and a
*client secret*. API access requires a **PRO** subscription.

!!! warning "Keep the secret secret"

    Anyone with the secret can issue badges in your name. Do not commit it:
    keep it in an environment variable, a `.env` file listed in `.gitignore`,
    or your platform's secret store.

## Create a client

Pass the credentials explicitly:

```python
from openbadgefactory import Client

obf = Client("YOUR_CLIENT_ID", "YOUR_CLIENT_SECRET")
```

or read them from the environment with
[`Client.from_env()`][openbadgefactory.Client.from_env]:

| Variable | Value |
|---|---|
| `OBF_CLIENT_ID` | your client id |
| `OBF_CLIENT_SECRET` | your client secret |
| `OBF_BASE_URL` | optional: another Open Badge Factory host, e.g. `https://factory.cancred.ca` for CanCred Factory |

```python
obf = Client.from_env()
```

The constructor never reads the environment: only `from_env()` does, so nothing
is picked up by surprise.

With [uv](https://docs.astral.sh/uv/), `uv run --env-file .env your_script.py`
loads a `.env` file for you.

## Check the connection

```python
print(obf.ping())  # True: the API is reachable and the credentials work
```

Wrong credentials raise
[`AuthenticationError`][openbadgefactory.exceptions.AuthenticationError];
see [Errors and retries](guide/errors.md).

## Close the client

The client keeps HTTP connections open to reuse them. Use it as a context
manager, so they are closed when you are done:

```python
with Client.from_env() as obf:
    badge = obf.badges.get("BADGE_ID")
```

or call [`close()`][openbadgefactory.Client.close] yourself. Create **one client**
and reuse it for many requests: it also caches the access token, which is
fetched on the first request and renewed before it expires.

## What the client offers

| Attribute | What it does | Guide |
|---|---|---|
| `obf.badges` | List, read, create, update and delete badges; download their images | [Badges](guide/badges.md) |
| `obf.events` | Issue badges, search events and recipients, revoke, manage evidence | [Issuing badges](guide/issuing.md) |
| `obf.ping()` | Check connection and credentials | |

Every method has an async twin in [`AsyncClient`](guide/async.md).
