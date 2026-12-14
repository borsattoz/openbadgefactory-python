# Issuing badges

`obf.events` issues badges and finds what was issued. In Open Badge Factory
every issuing is an **event**: one badge, issued at one time to one or more
**recipients**. Reference: [`Events`][openbadgefactory.resources.Events].

## Issue a badge

```python
result = obf.events.issue(
    "BADGE_ID",
    ["paperino@paperopoli.city", "pippo@topolinia.city"],
    event_name="Python course, December",
)
event_id = result.resource_id
```

!!! warning "Issuing is real"

    Recipients get the badge, and by default an e-mail about it. While you try
    things out, issue to yourself and pass `send_email=False`.

Recipients can be plain e-mail addresses, or
[`IssueRecipient`][openbadgefactory.models.IssueRecipient] objects to also set
the name shown in the badge and attach evidence:

```python
from openbadgefactory.models import EvidenceInput, IssueRecipient

obf.events.issue(
    "BADGE_ID",
    [
        "pippo@topolinia.city",
        IssueRecipient(
            email="paperino@paperopoli.city",
            name="Paolino Paperino",
            show_name=True,  # needs the recipient's consent
            evidence=[EvidenceInput(id="https://example.com/projects/42", name="Final project")],
        ),
    ],
)
```

Other options of [`issue()`][openbadgefactory.resources.Events.issue]:

| Argument | Meaning |
|---|---|
| `issued_on`, `expires_on` | Issuing and expiry time; timezone-aware `datetime` or Unix timestamp |
| `log_entry` | Your own data stored with the event, e.g. `{"course_id": 123}`; you can search by it later |
| `send_email`, `email_message` | Whether to notify recipients, and a custom e-mail instead of the badge's own |
| `criteria_add` | Text added to the badge criteria for this event only |
| `client_alias_id` | Issue as one of your sub-organisations |
| `show_report` | Whether the event appears in reports |

!!! info "Never issued twice by the client"

    If the connection drops after the request was sent, the client does **not**
    retry `issue()`: it cannot know whether the badge was issued. You get an
    error instead, and can check with `events.list()` before trying again.
    See [Errors and retries](errors.md).

## Label your application: `api_consumer_id`

Open Badge Factory stores an `api_consumer_id` with every event: a label for the
application that issued it, such as `"moodle-plugin"`. Set it once on the client
and every badge you issue carries it:

```python
obf = Client.from_env(api_consumer_id="my-app")
```

You can then find your application's events among those issued by other
tools or by hand, and override the label for a single call with
`issue(..., api_consumer_id="...")`. Without it, events are sent with no label.

## Find events and recipients

[`events.iter()`][openbadgefactory.resources.Events.iter] goes through issuing
events; [`events.iter_recipients()`][openbadgefactory.resources.Events.iter_recipients]
through the people who received a badge. Both accept the same filters, combined
with *and*:

```python
from datetime import datetime, timezone

since = datetime(2026, 1, 1, tzinfo=timezone.utc)

for event in obf.events.iter(api_consumer_id="my-app", begin=since):
    print(event.id, event.name, event.issued_at, event.recipient_count)

for recipient in obf.events.iter_recipients(log_entry={"course_id": 123}):
    print(recipient.email, recipient.assertion_id, recipient.revoked)
```

| Filter | Matches |
|---|---|
| `badge_id`, `event_name`, `email` | Badge, event name, recipient's e-mail |
| `api_consumer_id`, `client_alias_id` | Issuing application, sub-organisation |
| `log_entry` | Data stored at issue time: a dict like `{"course_id": 123}`, or the string `"course_id:123"` |
| `begin`, `end` | Issuing time range (timezone-aware `datetime` or Unix timestamp) |
| `order_by` | `"asc"` or `"desc"` |

`iter_recipients()` also takes `event_id`, for the recipients of one event.
[`events.get()`][openbadgefactory.resources.Events.get] returns one event with a
snapshot of the badge as it was when issued.

## Revoke

```python
obf.events.revoke(event_id, ["paperino@paperopoli.city"])
```

## Evidence

Evidence is attached to each issued badge (an *assertion*), identified by the
`assertion_id` of its [`Recipient`][openbadgefactory.models.Recipient]:

```python
from openbadgefactory.models import EvidenceInput

obf.events.add_evidence(
    event_id,
    assertion_id,
    [EvidenceInput(id="https://example.com/portfolio/paperino", name="Portfolio")],
)

for evidence in obf.events.assertion_evidence(event_id, assertion_id):
    print(evidence.id, evidence.name)

obf.events.delete_evidence(event_id, assertion_id, "https://example.com/portfolio/paperino")
```

`add_evidence()` adds to the existing evidence, so it is not retried
automatically either: a retry could add the same evidence twice.
[`evidence()`][openbadgefactory.resources.Events.evidence] returns the evidence
of every recipient of an event at once.
