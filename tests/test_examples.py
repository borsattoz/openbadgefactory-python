"""Run every script in ``examples/`` against the simulated API.

Examples go stale silently when the library changes; running them here makes
a renamed method or a changed model fail the test suite instead.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from typing import TYPE_CHECKING, Any

import httpx
import pytest

if TYPE_CHECKING:
    from types import ModuleType

    import respx

EXAMPLES = Path(__file__).parent.parent / "examples"
BADGES = "/v2/badge/ORG123"
CONTENT = {"language": "en", "name": "Python", "description": "d", "criteria": "c"}
PNG = b"\x89PNG\r\n\x1a\n fake image"


def load(name: str) -> ModuleType:
    """Import ``examples/<name>.py`` without making ``examples`` a package."""
    spec = importlib.util.spec_from_file_location(f"examples_{name}", EXAMPLES / f"{name}.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def badge_page(*ids: str) -> httpx.Response:
    result: list[dict[str, Any]] = [
        {"id": i, "name": f"Badge {i}", "ctime": 1_700_000_000} for i in ids
    ]
    return httpx.Response(200, json={"result": result, "total": len(ids)})


@pytest.fixture(autouse=True)
def credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    """What a user exports before running an example (``api`` mocks this host)."""
    monkeypatch.setenv("OBF_CLIENT_ID", "ORG123")
    monkeypatch.setenv("OBF_CLIENT_SECRET", "s3cret")
    monkeypatch.setenv("OBF_BASE_URL", "https://obf.test")


def test_every_example_is_tested() -> None:
    scripts = {path.stem for path in EXAMPLES.glob("*.py")}
    tested = {"ping", "list_badges", "download_badge_images", "async_list_badges", "issue_badge"}
    assert scripts == tested, "add a test for each new example"


def test_ping(api: respx.MockRouter, capsys: pytest.CaptureFixture[str]) -> None:
    api.get("/v2/client/ORG123/ping").mock(return_value=httpx.Response(200, json={"success": True}))

    assert load("ping").main() == 0
    assert "Connected to https://obf.test as ORG123" in capsys.readouterr().out


def test_ping_reports_failure(api: respx.MockRouter, capsys: pytest.CaptureFixture[str]) -> None:
    api.get("/v2/client/ORG123/ping").mock(
        return_value=httpx.Response(200, json={"success": False})
    )

    assert load("ping").main() == 1
    assert "reported a failure" in capsys.readouterr().out


def test_ping_handles_errors(api: respx.MockRouter, capsys: pytest.CaptureFixture[str]) -> None:
    api["token"].mock(return_value=httpx.Response(401))

    assert load("ping").main() == 1
    assert "Connection failed" in capsys.readouterr().out


def test_list_badges(api: respx.MockRouter, capsys: pytest.CaptureFixture[str]) -> None:
    route = api.get(BADGES).mock(return_value=badge_page("B1", "B2"))

    assert load("list_badges").main(["--drafts"]) == 0

    out = capsys.readouterr().out
    assert "B1  2023-11-14  Badge B1" in out
    assert "2 draft badge(s)" in out
    assert route.calls.last.request.url.params["draft"] == "true"


def test_download_badge_images(
    api: respx.MockRouter, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    api.get(BADGES).mock(return_value=badge_page("B1"))
    api.get(f"{BADGES}/image/B1").mock(
        return_value=httpx.Response(200, content=PNG, headers={"Content-Type": "image/png"})
    )
    folder = tmp_path / "images"

    assert load("download_badge_images").main([str(folder)]) == 0

    assert (folder / "B1.png").read_bytes() == PNG
    assert "image/png" in capsys.readouterr().out


def test_async_list_badges(api: respx.MockRouter, capsys: pytest.CaptureFixture[str]) -> None:
    api.get(BADGES).mock(return_value=badge_page("B1", "B2"))
    for badge_id in ("B1", "B2"):
        api.get(f"{BADGES}/{badge_id}").mock(
            return_value=httpx.Response(
                200, json={"id": badge_id, "primary_language": "en", "content": [CONTENT]}
            )
        )

    assert load("async_list_badges").main() == 0

    out = capsys.readouterr().out
    assert "B1  [en]  Python" in out
    assert "B2  [en]  Python" in out


@pytest.fixture
def issue_api(api: respx.MockRouter) -> respx.Route:
    api.get(f"{BADGES}/B1").mock(
        return_value=httpx.Response(
            200, json={"id": "B1", "primary_language": "en", "content": [CONTENT]}
        )
    )
    return api.post("/v2/event/ORG123/B1/issue").mock(
        return_value=httpx.Response(200, json={"success": True, "resource_id": "E1"})
    )


def test_issue_badge_dry_run(issue_api: respx.Route, capsys: pytest.CaptureFixture[str]) -> None:
    assert load("issue_badge").main(["B1", "ada@example.com"]) == 0

    out = capsys.readouterr().out
    assert "Badge: Python (B1)" in out
    assert "Dry run" in out
    assert not issue_api.called


def test_issue_badge(issue_api: respx.Route, capsys: pytest.CaptureFixture[str]) -> None:
    assert load("issue_badge").main(["B1", "ada@example.com", "--yes", "--no-email"]) == 0

    body = json.loads(issue_api.calls.last.request.content)
    assert body["api_consumer_id"] == "openbadgefactory-examples"
    assert body["send_email"] is False
    assert "Issued: event E1" in capsys.readouterr().out


def test_issue_badge_reports_errors(
    api: respx.MockRouter, capsys: pytest.CaptureFixture[str]
) -> None:
    api.get(f"{BADGES}/B1").mock(return_value=httpx.Response(404, json={"message": "No badge"}))

    assert load("issue_badge").main(["B1", "ada@example.com", "--yes"]) == 1
    assert "Failed: [404] No badge" in capsys.readouterr().out
