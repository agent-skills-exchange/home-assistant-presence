# Contributing — candidate

Keep this a standalone, optional Agent Skills package. Follow SKILL.md, README.md,
THREAT-MODEL.md and SETUP.md before changing access, routing or approval behaviour.
Keep runtime imports standard-library-only and public examples synthetic. Declare
feature/platform/service/credential requirements in dependencies.json; no Briar
service, Telegram, model provider or editor is an implicit offline dependency.

Development tooling is pinned in requirements-dev.txt. The setuptools 84.1.0
candidate replaces a vulnerable prior development pin. Qualify builds with this
exact backend in an isolated environment and retain release-specific evidence.
Do not treat an older wheel's build result as qualification of the new toolchain.

Run `python3 -m unittest discover -s tests -q`. Add positive and denial tests for
each changed boundary. Never use fixture identities or constant-True gates as
evidence of live authority. Do not add automatic installers, background polling,
new public endpoints or private deployment records.

Run commands from the package root. CI runs the dependency-free suite on Python
3.11 and 3.14. Its separate Python 3.14 packaging job installs only the seven
hash-locked wheels in requirements-ci.txt, verifies the pinned Exchange schema
with scripts/validate_exchange.py, and builds without further downloads.
The lock targets Linux x86_64 for its compiled development dependency; it does
not constrain the standard-library runtime. Actions use commit-pinned Node 24
versions, read-only repository permission and no persisted checkout credential.
An authored workflow is not evidence that hosted CI has passed.

Before Exchange admission, validate dependencies.json against the exact pinned
Exchange dependency schema, inspect isolated exact package bytes with static
SkillSpector and retain actual candidate/scanner/policy identities and findings.
Missing, failed, incomplete or blocking inspection denies activation. Static
inspection is not independent code review or permission to execute. Retain the
required risk-appropriate independent review and real CI before release.

Original contributions use the approved GPL-3.0-or-later licence; the full GPL v3
text is in LICENSE. Preserve any future third-party licences and
notices. Disclose assistance accurately with `Assisted-by: Briar`; never imply a
human or independent review occurred when it did not. Maintainers own releases.
