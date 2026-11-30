# Staged setup — not an activation instruction

1. Run the offline tests and synthetic example in README.md. These need no HA,
   Telegram, credentials, accounts or sensors. Keep the skill optional.
2. Privately choose one intended person and permitted existing HA entities.
   Record domain, explicit present/away states, measurement/liveness timestamp
   field and documented source semantics. Set source-specific age/dwell policy;
   assign the same independence group to a tracker and aggregates derived from it.
   Treat occupancy as anonymous and unknown when person attribution is absent.
3. Choose private local/away/unknown channel aliases and DND policy. Telegram is
   optional, never a universal requirement. Unknown has no default away fallback.
   Routine requests must not silently gain urgency or bypass DND.
4. Before live reads, obtain the installation owner's applicable bounded approval
   and integrate the existing live authority verifier with HAAdapter.gate. Resolve
   an approved HA credential out of band, never in chat or source. Verify HA
   permissions; don't promise entity-scoped/read-only credentials without proof.
   Configure an HTTPS origin and appropriate transport bounds. Qualify the exact
   integration's timestamp behaviour with a bounded, authorised observation.
5. Simulate presence-to-route decisions without sending. Compare a few explicitly
   user-confirmed cases including unknown/offline and shared-house occupancy.
   Do not retain a movement history as a side effect of qualification.
6. Before Telegram activation, separately authorise bot setup, private destination,
   credential resolution and a harmless test notice. A human creates/starts the
   bot in their trusted Telegram client as appropriate; do not paste bot tokens
   into chat. Store mappings and token references outside the public repository.
   Use an owner-only private journal directory, an exact-payload verifier callback,
   fixed minimal notices and explicitly bound request deadlines. Never use fixture
   constant-True gates in a live harness.
7. Use an existing approved HTTPS webhook receiver if available. Adding public
   infrastructure is a separate decision, not a prerequisite inferred by this
   package. Pass its actual secret header into receive_correlated_reply; bound
   incoming body size, age and rate at the host. Protect private IDs and journal.
   Without an authorised receiver, keep reply handling disabled; outbound notices
   may still point users to the trusted local interface. Do not start bot polling.
8. Integrate the external protected-action verifier at the real executor. Prove
   denial for missing, expired, replayed, revoked and action-substituted proof.
   This package does not implement that verifier, nor can its fixture tests prove
   the external executor enforces it. Telegram reply text is never a signature.
9. Run installation-specific acceptance checks and the owner's required security
   review. Public package integration uses the maintainers' recorded source review
   and CI, not an independent assessment of a private deployment. Inspect exact
   contents/history for private data before any separately approved publication;
   never publish an installation's credentials, mappings or contact destinations.

Removing or disabling the adapter must leave protected actions pending, not reduce
their approval requirements. Stop subscriptions or sends through their actual host
controls; unloading skill text alone does not revoke credentials or stop services.
