# Examples

Small, complete scripts showing how to use `openbadgefactory`. They read your
credentials from the environment with `Client.from_env()`:

| Variable | Value |
|---|---|
| `OBF_CLIENT_ID` | your organisation id |
| `OBF_CLIENT_SECRET` | an API secret from *Admin tools > API* (PRO subscription) |
| `OBF_BASE_URL` | optional, e.g. `https://factory.cancred.ca` for CanCred Factory |

Run them from the repository root:

```bash
export OBF_CLIENT_ID=... OBF_CLIENT_SECRET=...
uv run examples/ping.py
```

| Script | What it shows |
|---|---|
| [`ping.py`](ping.py) | Check connection and credentials; handle errors with `OBFError` |
| [`list_badges.py`](list_badges.py) | Iterate over every badge with `badges.iter()` |
| [`download_badge_images.py`](download_badge_images.py) | Download badge images with `badges.download_image()` |
| [`async_list_badges.py`](async_list_badges.py) | `AsyncClient`: fetch many badges concurrently |
| [`issue_badge.py`](issue_badge.py) | Issue a badge with `events.issue()` and an `api_consumer_id` (dry run by default) |

The examples only read data, except `issue_badge.py`, which issues a real badge
(and e-mails the recipients) only when run with `--yes`.
They are run by the test suite (`tests/test_examples.py`) against a simulated
API, so they stay in sync with the library.
