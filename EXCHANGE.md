# Agent Skills Exchange preparation

Destination confirmed by the user: https://github.com/agent-skills-exchange

The Exchange's `briar-harness` catalogue requires separate skill repositories.
Repository: `agent-skills-exchange/home-assistant-presence`. Candidate source
belongs on the development branch only; it is unreleased and inactive.
This package is optional; do not place its implementation in the always-loaded core.

Read the public product/contribution rules from `briar-harness` and the existing
`home-assistant-status-light` contribution rules. Dependency schema validation
uses `briar-harness` revision `aa66fa090f2b743249b91d5787adeacfa4d665cf`, file
`src/agent_skills_exchange/schemas/dependencies-v1.json`, SHA-256
`4eb294994ba61661b5558ab5f60735bcb1404a137270bc4a6a806412a7a609ce`.
Source: https://github.com/agent-skills-exchange/briar-harness

The public skill now references dependencies.json using the Exchange metadata
extension. Feature-scoped declarations separate offline evaluation, live HA,
Telegram notices, Telegram replies, development tooling and GitHub CI. Runtime imports use
only the Python standard library. requirements-dev.txt records exact resolved
build/schema-validation dependencies; it is not a silent installer or a runtime
dependency. No other skills or particular editor/Briar host are required.

requirements-ci.txt separately hash-locks the seven wheel-only CI tools for
Python 3.14 on Linux x86_64. CI validates the manifest against the pinned schema
and runs the standard-library suite on Python 3.11 and 3.14. Hosted execution
is not yet qualified; the declared workflow alone proves no successful run.

Declared platform: Linux x86_64/aarch64 with CPython 3.11+. Actual local test host:
Ubuntu 26.04 x86_64, CPython 3.14.4. Synthetic tests do not qualify all declared
platforms or any live HA/Telegram/host-verifier version. Broader OS support is not
claimed. Requalify exact candidate bytes after material changes.

## Release work still required

- Original contributions now use GPL-3.0-or-later under the signed delivery scope;
  LICENSE contains the complete GPL v3 text copied from the pinned Exchange source.
  No third-party runtime source is vendored in this candidate.
- Complete native review admission for the separate repository, then apply its
  contribution, signing and review/publication requirements. An organisation URL
  alone does not authorise repository creation, push or release. The task's
  separately verified delivery scope does not waive unresolved service admission.
- Run static SkillSpector on isolated exact bytes and retain scanner/policy/
  candidate bindings. Do not call that independent review or live permission.
- Complete genuine required independent review and CI for the release candidate.
- Publish the skill and any pinned catalogue reference only under the applicable
  approval. No placeholder revision, digest or successful review may be invented.

Local preparation does not activate HA reads, bot setup, Telegram sends, webhook
registration, monitoring or a protected-action executor. Public callbacks support
the user's existing deterministic workload policy; no author-specific hardware
key, identity or personal deployment path is a shipped prerequisite.

Assisted-by: Briar
