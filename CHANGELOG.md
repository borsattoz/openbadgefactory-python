# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).
Until 1.0, minor releases may contain breaking changes: they are listed under **Changed**.

## [Unreleased]

## [0.1.0a3] - 2026-12-15

### Added

- `Badge.to_request()` builds the request to update a badge read from the API,
  with only the given fields changed. It raises an error rather than reset a
  field the API did not send, or send an image that is not a PNG.
- User guide: how to change a badge, and how to work with categories and tags.

## [0.1.0a2] - 2026-12-15

### Added

- Documentation site at <https://borsattoz.github.io/openbadgefactory-python/>,
  with a user guide, the examples and the API reference.

### Changed

- Docstrings rewritten for the API reference, with links between classes.
- `Client.badges`, `Client.events` and their async counterparts are declared on
  the class, so type checkers and editors see them.

### Fixed

- README: installing does not need `--pre` while only pre-releases exist.

## [0.1.0a1] - 2026-12-04

### Added

- `Client` and `AsyncClient`, with `from_env()` to read credentials from `OBF_CLIENT_ID`,
  `OBF_CLIENT_SECRET` and `OBF_BASE_URL`.
- OAuth2 client credentials authentication, with cached and automatically renewed tokens.
- Retries with exponential backoff and `Retry-After` for connection errors, `429` and `5xx`;
  non-idempotent requests are never retried once they may have reached the API.
- `badges`: list, iterate, get, create, update, delete, list and download images.
- `events`: issue, list, iterate, get, recipients, revoke, and assertion evidence.
- Typed models generated from the OBF OpenAPI spec, version 202608.
- Exception hierarchy rooted in `OBFError`.
- Runnable examples in `examples/`.

[Unreleased]: https://github.com/borsattoz/openbadgefactory-python/compare/v0.1.0a3...HEAD
[0.1.0a3]: https://github.com/borsattoz/openbadgefactory-python/compare/v0.1.0a2...v0.1.0a3
[0.1.0a2]: https://github.com/borsattoz/openbadgefactory-python/compare/v0.1.0a1...v0.1.0a2
[0.1.0a1]: https://github.com/borsattoz/openbadgefactory-python/releases/tag/v0.1.0a1
