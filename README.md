# Home Assistant presence — inactive development candidate

An optional public-skill candidate, not a release or installed integration.
Python 3.11+, standard-library runtime; no network activity on import or in the
offline CLI. The HA HTTP transport connects only when explicitly invoked.
Assisted-by: Briar.

Run from this directory:

```sh
python3 -m unittest discover -s tests -v
python3 -m ha_presence.cli evaluate < examples/evaluate.json
python3 -m ha_presence.cli schema --contract route
```

## Current API

`evaluate(sources, observations, now, policy_revision, clock_skew_seconds=0)`
returns a minimal snapshot without source IDs or raw telemetry. Sources have
`key`, `kind` (person_linked/occupancy), `independence_group`, positive
`max_age_seconds`, and optional `dwell_seconds`. Observations have `source`,
normalised `state` (present/away/unknown), `observed_at`, and `stable_since`.
Timestamps require explicit timezones. The adapter must prove measurement and
stable-state semantics: a cache read, `last_changed`, or arbitrary `last_updated`
must not be substituted for a fresh observation. Independence groups prevent
counting a phone and a `person` aggregate using that same phone as corroboration.

`route(snapshot, policy, now, purpose, request_id, sensitivity="minimal",
availability="unknown", preference_expires_at=None)` returns a simulated
notify/defer/unavailable decision. Purpose is information/agreement/protected_approval.
Request IDs and channel aliases must be opaque, non-sensitive identifiers.
Policy contains revision, route_ttl_seconds, routes (present/away/unknown aliases),
and channels (alias → eligible and allow_sensitive). No default routes exist.
Expired presence becomes unknown; a current DND preference defers all requests.
The API does not infer availability from presence or device activity.

CLI operations accept the corresponding keyword arguments as JSON on stdin.
Version 1 JSON Schemas are available through the schema command for evaluate,
route and snapshot. The CLI validates these contracts with its dependency-free
validator, rejecting unknown fields, duplicate keys, non-finite JSON numbers and
wrong types. Omitting input schema_version selects v1 for compatibility. Python
library callers are trusted adapters; they should validate untrusted JSON with
`contracts.validate` before creating policy objects. Arbitrary HA data is not an
accepted CLI contract.
Policy, observations and preference declarations must come from a trusted private
adapter, not from untrusted message text or an LLM claiming authority.

## Private deployment boundary

Store private configuration and secrets outside this directory and any public
repository. Do not add real HA URLs, entity mappings, sensor logs, user IDs,
Telegram destinations, tokens or authority records to examples or tests.
The current package has no automatic telemetry retention.

Telegram is the proposed first away transport, not an active transport. The
notification boundary restricts the configured private destination, binds exact
content/destination to a required live gate callback and deduplicates persistently.
The reply parser checks webhook secret, private sender/chat binding, rejects
forwarded input and always returns untrusted text, never an approval verdict.
Bot chats are not end-to-end encrypted. Start with minimal notices, not sensitive
action contents. Telegram API acceptance is not delivery, reading or approval.
No protected action executor belongs in the Telegram adapter.

The HA connector uses named entity reads and no arbitrary service-call
or history passthrough. A read-only MCP flag is not a scoped HA credential. Keep
any broader credential behind the trusted local allowlisting adapter; document
the remaining compromise risk. Validate TLS and integration-specific freshness.
Never copy insecure TLS or SSH settings from a private installation into defaults.

## Connector APIs and deployment limitations

`ha.EntityMapping` privately binds each Source to one entity, explicit present/away
states, an observation field and a required semantics note. Supported domains are
person, device_tracker and binary_sensor; binary sensors cannot be person-linked.
Unmapped named zones remain unknown: add only explicitly permitted raw zone states
to the private mapping. There is no blanket "anything not home means away" rule.
Use an integration-specific ISO timestamp attribute, or explicitly opt into HA
`last_reported` only after verifying that source reports indicate fresh evidence.
`last_reported` is not universally a fresh physical measurement. Without a valid
timestamp and `last_changed` stable-state time, the adapter returns unknown.

`ha.HAAdapter(mappings, transport, gate=...)` calls the gate on the exact entity
tuple for every collection. Gate failure/exception denies all reads. Its transport
can be a fake or `ha.EntityHTTP`, which verifies TLS, rejects redirects, bounds
responses using installation-supplied limits, redacts errors and exposes GET-only
entity reads. HTTP-only HA installations need a separately designed secure local
transport; insecure HTTP is not enabled as a shortcut. No live source semantics
or HA-version compatibility have been verified by the synthetic tests.

`telegram.TelegramNotifier` uses an injected `send_notice(chat_id, text)` transport
and exact-payload gate. It sends fixed minimal templates with opaque request IDs,
not arbitrary confidential content or approval links. `RequestStore` uses SQLite
outside the public package. Protect its parent directory and database with owner-
only access before deployment. A committed uncertain record precedes each network
attempt; API acceptance is recorded separately. Timeouts/ambiguous responses never
retry automatically, even across restart. Same ID with different notice contents
is rejected. There is currently no automatic reconciliation or fallback transport.

The reply parser is not a webhook server. The host must enforce HTTPS, request
limits and exact webhook-header provenance. Use `receive_correlated_reply`, not
the lower-level parser alone, for persisted update-ID replay rejection and pending
request correlation. Replies must target the stored Telegram message ID, come
from the bound private user/chat, be within the accepted message-age window, and
precede request expiry. A trusted host calls `RequestStore.resolve` to cancel
further replies after resolution/cancellation. No reply can execute an action.
Gate callbacks are integration contracts, not implemented cryptographic verifiers;
passing `lambda _: True` is only a fixture, never proof of live authority.

`telegram_http.TelegramHTTP` is an opt-in HTTPS transport for fixed-origin
sendMessage calls, with TLS verification, redirect denial, no automatic retries
and redacted errors. Constructor receives an authorised token from the host's
secret resolver; it does not fetch a token or activate a bot. Notices request a
reply but contain no approval action button. `TelegramNotifier.send` accepts an
explicit `request_expires_at` independently of the route's short freshness window;
that deadline is bound into the exact send gate payload. If omitted, it defaults
conservatively to route expiry. A correlated reply is still untrusted input even
when it says "yes" to a protected-approval notice.

## Publication and live setup are separate

Public package integration requires our own recorded source review, passing CI,
exact-source static inspection and publication-content checks. This is not an
independent security review. Original work is GPL-3.0-or-later; see LICENSE.

Before any live use, the installation owner must separately authorise and qualify
the HA sources, credentials, authority integration and real-installation tests.
Reply handling also needs a secure authorised receiver. None of those steps,
bot setup, messages, subscriptions or protected-action execution is activated
by publishing or installing this package.
See THREAT-MODEL.md for trust boundaries and SETUP.md for the staged setup.
The user has selected Agent Skills Exchange as the destination. EXCHANGE.md
records its separate-repository format, pinned schema and remaining
review/publication requirements. A development branch is a reviewable candidate,
not an accepted release. Source integration is not installation activation.
