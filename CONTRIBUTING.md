# Contributing

Thanks for your interest in `openbadgefactory`! Bug reports, ideas and pull
requests are all welcome.

## Reporting a bug

Open an [issue](https://github.com/borsattoz/openbadgefactory-python/issues) with:

- the library version (`python -c "import openbadgefactory; print(openbadgefactory.__version__)"`);
- a minimal piece of code that shows the problem;
- what you expected and what happened, with the full traceback.

**Never paste your client secret or access tokens.**
For security issues, follow [SECURITY.md](https://github.com/borsattoz/openbadgefactory-python/blob/main/SECURITY.md) instead.

## Development setup

You need [uv](https://docs.astral.sh/uv/). Then:

```bash
git clone https://github.com/borsattoz/openbadgefactory-python.git
cd openbadgefactory-python
uv sync                       # creates .venv with the dev dependencies
uv run pre-commit install     # runs ruff and mypy on every commit
```

## Checks

These are the same checks that CI runs; all of them must pass:

```bash
uv run ruff check
uv run ruff format --check
uv run mypy
uv run pyright
uv run pytest                 # unit tests, 100% coverage required
uv run --group codegen scripts/update_spec.py --check
```

The tests never contact the real API: HTTP calls are simulated with
[respx](https://lundberg.github.io/respx/).

## Documentation

The documentation site is built with [Zensical](https://zensical.org) from
`docs/`, and published to GitHub Pages on every push to `main`:

```bash
uv run --group docs zensical serve                   # live preview on http://localhost:8000
uv run --group docs zensical build --clean --strict  # the same check as CI
```

- The API reference is generated from the docstrings (Google style). Link to
  other objects with `` [`Client.close`][openbadgefactory.Client.close] ``.
- Some pages include parts of `README.md`, `CHANGELOG.md`, `CONTRIBUTING.md`
  and the scripts in `examples/` with `--8<--`: edit those files, not a copy.

## The OpenAPI spec and generated models

`src/openbadgefactory/_generated.py` is generated from the pinned spec in `spec/`:
**do not edit it by hand**. To update to a new upstream spec:

```bash
uv run --group codegen scripts/update_spec.py            # download and regenerate
uv run --group codegen scripts/update_spec.py --offline  # regenerate from spec/ only
```

Then adapt `models.py` and the resources if needed, and mention the new spec
version in `CHANGELOG.md`.

## Pull requests

- Keep each pull request focused on one change.
- Add tests for new behaviour and for fixed bugs.
- Add public API changes to the `[Unreleased]` section of `CHANGELOG.md`.
- New examples go in `examples/`, with a test in `tests/test_examples.py`.

## Releasing (maintainers)

1. Move the `[Unreleased]` entries of `CHANGELOG.md` to a new version section.
2. Set the version: `uv version 0.2.0` (or `uv version --bump minor`).
3. Commit, then tag and push: `git tag -a v0.2.0 -m "0.2.0" && git push --follow-tags`.
4. The `Release` workflow builds, publishes to TestPyPI and PyPI (after approval)
   and creates the GitHub release.
