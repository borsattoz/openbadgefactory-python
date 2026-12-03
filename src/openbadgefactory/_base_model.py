"""Base class for every model, generated or hand-written.

Kept in its own module, with no imports from the rest of the package, so that
``_generated.py`` can import it without circular imports.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict

__all__ = ["OBFModel"]


class OBFModel(BaseModel):
    """Common configuration for Open Badge Factory models.

    - ``extra="allow"``: fields the API adds after the spec version we were
      generated from are kept (in ``model_extra``) instead of raising errors.
    - ``frozen=True``: models are immutable and hashable; use
      ``model.model_copy(update={...})`` to derive a modified copy.
    - ``populate_by_name=True``: fields renamed with an alias (e.g. a Python
      keyword in the spec) can set by either name.
    """

    model_config = ConfigDict(
        extra="allow",
        frozen=True,
        populate_by_name=True,
    )

    def to_payload(self) -> dict[str, Any]:
        """Serialize as a JSON request body.

        Only fields that were explicitly set are sent: the API tells "missing"
        (use the server default) apart from ``null`` (clear the value).
        """
        return self.model_dump(mode="json", by_alias=True, exclude_unset=True)
