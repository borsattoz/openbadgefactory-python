"""Resource namespaces of the clients (``client.badges``, ``client.events``)."""

from .badges import AsyncBadges, Badges
from .events import AsyncEvents, Events

__all__ = ["AsyncBadges", "AsyncEvents", "Badges", "Events"]
