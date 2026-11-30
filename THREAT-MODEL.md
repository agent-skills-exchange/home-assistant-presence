# Trust boundaries and current limits

This is a local candidate, not a security review or live enforcement claim.

| Threat / failure | Current control | Remaining boundary |
| --- | --- | --- |
| Phone left at home or spoofed tracker | Explicit person/device mapping; disagreements/unstable transitions yield unknown | A consistent false signal can misroute a notice; presence is never identity proof |
| Someone else triggers occupancy | Occupancy cannot establish person presence; binary occupancy cannot be person-linked | Private configuration must not mislabel another source as person-linked |
| Old HA data appears fresh | Explicit source timestamp semantics, age, dwell, clock checks | Integration must actually measure/report what its private semantics note claims |
| HA outage or malformed response | Unknown state, redacted error, configured response limit | No demonstrated availability guarantee |
| Raw telemetry leaks to harness | Named-entity reads; return normalised observation/snapshot, not attributes | Local adapter sees selected entity payloads; broader HA credential compromise remains a risk |
| Prompt injection through HA names | Attributes never become instructions or message content | Calling harness must maintain normal untrusted-input handling |
| Credential theft / redirect | Secret injection only, HTTPS verification, redirect rejection, redacted transport errors | Host memory, OS, TLS trust/proxy configuration and secret resolver remain trusted |
| Telegram notice sent to wrong destination | Private destination fixed; exact payload permission callback | Callback and trusted host must perform real live authority checks, not return a constant |
| Duplicate send after timeout or restart | SQLite claim committed before attempt; uncertain state blocks retry | No automated uncertain-state reconciliation; SQLite/store loss requires deliberate recovery |
| Forged/replayed Telegram update | Webhook secret + private IDs + pending message/time correlation + persistent update dedup | Host must supply real webhook header, enforce HTTPS/body limits and protect journal/secret |
| Telegram "yes" executes protected action | No executor or approval verdict; reply tagged untrusted and execution_authorized=false | External executor must independently verify exact current action-bound proof |
| Secret/private data published | Only synthetic examples; private config external; ignore patterns | Exact release tree/history still needs review; ignore patterns alone are insufficient |

Library functions are not a sandbox. Anyone who controls the Python process can
call network transports directly or replace gates; code cannot manufacture an
OS/runtime privilege boundary. Deploy behind the existing trusted harness with
credential separation and mandatory authorisation checks at the real executor.
Only the trusted host may provide policy, clock, subject bindings and gate callbacks.

Protected actions remain pending if the verifier is unavailable. Transport
acceptance, authenticated Telegram account access, matching sender IDs and even a
successful reply correlation are not identity proof, consent or an action grant.
The public package intentionally does not embed a particular user's root identity.

No camera/microphone capture, location history query, entity discovery, message
account inspection, ambient monitoring, public endpoint or automatic polling is
implemented. No live deployment has been tested. Public package integration uses
our own recorded source review and CI; no independent security review is claimed.
