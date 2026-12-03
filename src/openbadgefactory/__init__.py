"""Unofficial Python client for the Open Badge Factory REST API."""

from ._client import AsyncClient, Client
from ._spec import API_SPEC_VERSION
from ._version import __version__
from .exceptions import (
    APIConnectionError,
    APIError,
    APITimeoutError,
    AuthenticationError,
    BadRequestError,
    NotFoundError,
    OBFError,
    PermissionDeniedError,
    RateLimitError,
    ResponseValidationError,
    ServerError,
)
from .models import Badge, Event, Evidence, OperationResult, Page, Recipient

__all__ = [
    "API_SPEC_VERSION",
    "APIConnectionError",
    "APIError",
    "APITimeoutError",
    "AsyncClient",
    "AuthenticationError",
    "BadRequestError",
    "Badge",
    "Client",
    "Event",
    "Evidence",
    "NotFoundError",
    "OBFError",
    "OperationResult",
    "Page",
    "PermissionDeniedError",
    "RateLimitError",
    "Recipient",
    "ResponseValidationError",
    "ServerError",
    "__version__",
]
