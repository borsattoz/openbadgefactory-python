# Models

Models are immutable [Pydantic](https://docs.pydantic.dev/) models, generated
from the OpenAPI spec of Open Badge Factory and given stable names here.
Import them from `openbadgefactory.models`.

Times are Unix timestamps, as in the API (`ctime`, `issued_on`...); the
`*_at` properties return them as timezone-aware datetimes.
Unknown fields sent by a newer API are kept, not rejected.

## Badges

::: openbadgefactory.models.BadgeSummary
    options:
      heading_level: 3
      inherited_members: true

::: openbadgefactory.models.Badge
    options:
      heading_level: 3
      inherited_members: true

::: openbadgefactory.models.BadgeContent
    options:
      heading_level: 3
      inherited_members: true

::: openbadgefactory.models.BadgeImage
    options:
      heading_level: 3
      inherited_members: true

::: openbadgefactory.models.ImageFile
    options:
      heading_level: 3
      inherited_members: true

::: openbadgefactory.models.BadgeRequest
    options:
      heading_level: 3
      inherited_members: true

::: openbadgefactory.models.BadgeChanges
    options:
      heading_level: 3

## Issuing

::: openbadgefactory.models.EventSummary
    options:
      heading_level: 3
      inherited_members: true

::: openbadgefactory.models.Event
    options:
      heading_level: 3
      inherited_members: true

::: openbadgefactory.models.EventBadge
    options:
      heading_level: 3
      inherited_members: true

::: openbadgefactory.models.Recipient
    options:
      heading_level: 3
      inherited_members: true

::: openbadgefactory.models.IssueRecipient
    options:
      heading_level: 3
      inherited_members: true

::: openbadgefactory.models.EmailMessage
    options:
      heading_level: 3
      inherited_members: true

## Evidence

::: openbadgefactory.models.Evidence
    options:
      heading_level: 3
      inherited_members: true

::: openbadgefactory.models.EvidenceInput
    options:
      heading_level: 3
      inherited_members: true

::: openbadgefactory.models.AssertionEvidence
    options:
      heading_level: 3
      inherited_members: true

## Results

::: openbadgefactory.models.OperationResult
    options:
      heading_level: 3
      inherited_members: true

::: openbadgefactory.models.Page
    options:
      heading_level: 3
      inherited_members: true
