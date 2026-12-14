# openbadgefactory

An unofficial, typed Python client for the
[Open Badge Factory](https://openbadgefactory.com) REST API (v2).

```python
from openbadgefactory import Client

with Client.from_env(api_consumer_id="my-app") as obf:
    for badge in obf.badges.iter():
        print(badge.id, badge.name)

    obf.events.issue("BADGE_ID", ["ada@example.com"], event_name="Python course")
```

!!! note "Unofficial and in alpha"

    This project is **not affiliated with or endorsed by** Open Badge Factory Ltd.
    It is an independent client built on the public
    [OpenAPI specification](https://openbadgefactory.com/obf-api-v2/openapi-public.yaml).
    It is in **alpha**: its API may still change between `0.x` releases.

## Features

--8<-- "README.md:features"

## Installation

--8<-- "README.md:installation"

## Where next

<div class="grid cards" markdown>

- **[Getting started](getting-started.md)**

    Credentials, your first requests, and how to close the client.

- **[Issuing badges](guide/issuing.md)**

    Issue badges, find what you issued, revoke, attach evidence.

- **[Examples](examples.md)**

    Complete scripts you can run against your own organisation.

- **[API reference](reference/clients.md)**

    Every class, method and model, generated from the source code.

</div>
