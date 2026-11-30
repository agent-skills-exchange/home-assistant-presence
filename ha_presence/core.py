"""Pure, deterministic policy functions. No credentials, I/O or sending."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import math
import re


def instant(value):
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("timezone-aware timestamp required")
    return value.astimezone(timezone.utc)


def timestamp(value):
    return value.isoformat().replace("+00:00", "Z") if value else None


def seconds(value, positive=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("duration must be numeric")
    if not math.isfinite(value) or value < 0 or (positive and value == 0):
        raise ValueError("invalid duration")
    return value


@dataclass(frozen=True)
class Source:
    key: str
    kind: str
    independence_group: str
    max_age_seconds: float
    dwell_seconds: float = 0

    def __post_init__(self):
        if not self.key or not self.independence_group:
            raise ValueError("source and independence group required")
        if self.kind not in {"person_linked", "occupancy"}:
            raise ValueError("unsupported source kind")
        seconds(self.max_age_seconds, positive=True)
        seconds(self.dwell_seconds)


@dataclass(frozen=True)
class Observation:
    source: str
    state: str
    observed_at: str
    stable_since: str


def evaluate(sources, observations, *, now, policy_revision, clock_skew_seconds=0):
    """Evaluate already-normalised, permitted observations for a single subject.

    observed_at must denote physical observation/liveness under source semantics,
    not a cache read time. stable_since must come from a trusted adapter or
    source history, never from an LLM guess. Exact duplicate source input fails.
    """
    now = instant(now)
    seconds(clock_skew_seconds)
    if not isinstance(policy_revision, str) or not policy_revision:
        raise ValueError("policy revision required")
    sources = list(sources)
    by_key = {s.key: s for s in sources}
    if len(by_key) != len(sources):
        raise ValueError("duplicate source configuration")
    seen, accepted, reasons = set(), [], set()
    person_transition_pending = False
    for obs in observations:
        if obs.source not in by_key:
            raise ValueError("unpermitted source")
        if obs.source in seen:
            raise ValueError("duplicate observation")
        seen.add(obs.source)
        source = by_key[obs.source]
        if obs.state not in {"present", "away", "unknown"}:
            raise ValueError("invalid normalised state")
        if obs.state == "unknown":
            reasons.add("SOURCE_UNKNOWN")
            continue
        try:
            observed, stable = instant(obs.observed_at), instant(obs.stable_since)
        except (ValueError, TypeError, OverflowError):
            reasons.add("INVALID_TIMESTAMP")
            continue
        if observed > now + timedelta(seconds=clock_skew_seconds) or stable > observed:
            reasons.add("INVALID_TIMESTAMP")
            continue
        expires = observed + timedelta(seconds=source.max_age_seconds)
        if expires <= now:
            reasons.add("STALE_EVIDENCE")
            continue
        if stable > now - timedelta(seconds=source.dwell_seconds):
            reasons.add("TRANSITION_PENDING")
            person_transition_pending |= source.kind == "person_linked"
            continue
        if source.kind == "occupancy":
            reasons.add("OCCUPANCY_NOT_PERSON_IDENTITY")
            continue
        accepted.append((source, obs.state, observed, expires))
    if set(by_key) - seen:
        reasons.add("SOURCE_MISSING")
    states = {a[1] for a in accepted}
    presence, quality = "unknown", "none"
    if person_transition_pending:
        reasons.add("PERSON_TRANSITION_UNSETTLED")
    elif len(states) > 1:
        quality = "conflicting"
        reasons.add("PERSON_LINKED_SIGNALS_CONFLICT")
    elif states:
        presence = next(iter(states))
        groups = {a[0].independence_group for a in accepted}
        quality = "corroborated" if len(groups) > 1 else "single_source"
        reasons.add("FRESH_PERSON_LINKED_EVIDENCE")
    else:
        reasons.add("NO_USABLE_PERSON_EVIDENCE")
    return {
        "schema_version": 1,
        "subject": "self",
        "presence": presence,
        "availability": "unknown",
        "quality": quality,
        "evaluated_at": timestamp(now),
        "evidence_observed_at": timestamp(min((a[2] for a in accepted), default=None)),
        "valid_until": timestamp(min(a[3] for a in accepted)) if len(states) == 1 and not person_transition_pending else None,
        "reason_codes": sorted(reasons),
        "policy_revision": policy_revision,
    }


def route(snapshot, policy, *, now, purpose, request_id, sensitivity="minimal",
          availability="unknown", preference_expires_at=None):
    """Propose only. No function here sends or approves anything.

    Policy has explicit routes for present/away/unknown, and channels mapping
    opaque aliases to eligible + sensitivity. Aliases must not be addresses.
    """
    now = instant(now)
    if purpose not in {"information", "agreement", "protected_approval"}:
        raise ValueError("unsupported purpose")
    if sensitivity not in {"minimal", "sensitive"}:
        raise ValueError("unsupported sensitivity")
    if not isinstance(request_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", request_id):
        raise ValueError("opaque request id required")
    if availability not in {"available", "do_not_disturb", "unknown"}:
        raise ValueError("invalid availability")
    if availability != "unknown" and (
        preference_expires_at is None or instant(preference_expires_at) <= now
    ):
        availability = "unknown"
    ttl = seconds(policy["route_ttl_seconds"], positive=True)
    revision = policy["revision"]
    if not isinstance(revision, str) or not revision:
        raise ValueError("routing revision required")
    result = {"schema_version": 1, "decision": "defer", "channel": None,
              "request_id": request_id, "purpose": purpose,
              "reason_codes": [], "valid_until": timestamp(now + timedelta(seconds=ttl)),
              "policy_revision": revision, "simulated": True,
              "execution_authorized": False}
    if availability == "do_not_disturb":
        result["reason_codes"] = ["DO_NOT_DISTURB"]
        return result
    state = "unknown"
    if snapshot.get("schema_version") == 1 and snapshot.get("subject") == "self":
        try:
            valid = instant(snapshot["valid_until"])
            evaluated = instant(snapshot["evaluated_at"])
            if evaluated <= now < valid and snapshot.get("presence") in {"present", "away"}:
                state = snapshot["presence"]
                result["valid_until"] = timestamp(min(valid, now + timedelta(seconds=ttl)))
        except (KeyError, ValueError, TypeError, OverflowError):
            pass
    alias = policy.get("routes", {}).get(state)
    if alias is None:
        result["reason_codes"] = ["NO_CONFIGURED_ROUTE"]
        return result
    if not isinstance(alias, str) or not re.fullmatch(r"[a-z][a-z0-9_-]{0,47}", alias):
        raise ValueError("opaque channel alias required")
    channel = policy.get("channels", {}).get(alias, {})
    if channel.get("eligible") is not True:
        result.update(decision="unavailable", reason_codes=["CHANNEL_NOT_ELIGIBLE"])
    elif sensitivity == "sensitive" and channel.get("allow_sensitive") is not True:
        result["reason_codes"] = ["CONTENT_TOO_SENSITIVE"]
    else:
        result.update(decision="notify", channel=alias,
                      reason_codes=["ROUTE_PROPOSED_NOT_SENT"])
    return result
