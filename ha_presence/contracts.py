"""Version 1 JSON Schemas and dependency-free validation of this schema subset."""

import copy
import math
import re

from .core import instant


def obj(properties, required=None):
    return {"type": "object", "properties": properties, "required": list(properties) if required is None else required,
            "additionalProperties": False}


def choice(*values):
    return {"type": "string", "enum": list(values)}


IDENTIFIER = {"type": "string", "pattern": r"^[A-Za-z0-9_.-]{1,128}$"}
ALIAS = {"type": "string", "pattern": r"^[a-z][a-z0-9_-]{0,47}$"}
DATE = {"type": "string", "format": "date-time"}
NULL_DATE = {"type": ["string", "null"], "format": "date-time"}
POSITIVE = {"type": "number", "exclusiveMinimum": 0}
NONNEGATIVE = {"type": "number", "minimum": 0}
SOURCE = obj({"key": IDENTIFIER, "kind": choice("person_linked", "occupancy"),
              "independence_group": IDENTIFIER, "max_age_seconds": POSITIVE,
              "dwell_seconds": NONNEGATIVE},
             ["key", "kind", "independence_group", "max_age_seconds"])
OBSERVATION = obj({"source": IDENTIFIER, "state": choice("present", "away", "unknown"),
                   "observed_at": {"type": "string"}, "stable_since": {"type": "string"}})
SNAPSHOT = obj({"schema_version": {"type": "integer", "enum": [1]},
                "subject": choice("self"), "presence": choice("present", "away", "unknown"),
                "availability": choice("available", "do_not_disturb", "unknown"),
                "quality": choice("corroborated", "single_source", "conflicting", "none"),
                "evaluated_at": DATE, "evidence_observed_at": NULL_DATE, "valid_until": NULL_DATE,
                "reason_codes": {"type": "array", "items": IDENTIFIER}, "policy_revision": IDENTIFIER})
CHANNEL = obj({"eligible": {"type": "boolean"}, "allow_sensitive": {"type": "boolean"}}, ["eligible"])
POLICY = obj({"revision": IDENTIFIER, "route_ttl_seconds": POSITIVE,
              "routes": obj({state: {"type": ["string", "null"], "pattern": ALIAS["pattern"]}
                             for state in ("present", "away", "unknown")}, []),
              "channels": {"type": "object", "patternProperties": {ALIAS["pattern"]: CHANNEL}, "additionalProperties": False}})
EVALUATE = obj({"schema_version": {"type": "integer", "enum": [1]},
                "sources": {"type": "array", "items": SOURCE},
                "observations": {"type": "array", "items": OBSERVATION},
                "now": DATE, "policy_revision": IDENTIFIER, "clock_skew_seconds": NONNEGATIVE},
               ["sources", "observations", "now", "policy_revision"])
ROUTE = obj({"schema_version": {"type": "integer", "enum": [1]}, "snapshot": SNAPSHOT,
             "policy": POLICY, "now": DATE,
             "purpose": choice("information", "agreement", "protected_approval"),
             "request_id": {"type": "string", "pattern": r"^[A-Za-z0-9_-]{1,128}$"},
             "sensitivity": choice("minimal", "sensitive"),
             "availability": choice("available", "do_not_disturb", "unknown"),
             "preference_expires_at": NULL_DATE},
            ["snapshot", "policy", "now", "purpose", "request_id"])
CONTRACTS = {"evaluate": EVALUATE, "route": ROUTE, "snapshot": SNAPSHOT}


def schema(name):
    result = copy.deepcopy(CONTRACTS[name])
    result["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    result["title"] = "home-assistant-presence " + name + " v1"
    return result


def _check(value, spec):
    types = spec["type"]
    types = types if isinstance(types, list) else [types]
    checks = {"null": value is None, "boolean": type(value) is bool,
              "integer": type(value) is int,
              "number": type(value) in (int, float) and math.isfinite(value),
              "string": isinstance(value, str), "array": isinstance(value, list),
              "object": isinstance(value, dict)}
    if not any(checks[t] for t in types):
        raise ValueError("input does not match contract")
    if "enum" in spec and value not in spec["enum"]:
        raise ValueError("input does not match contract")
    if isinstance(value, dict):
        if any(key not in value for key in spec.get("required", [])):
            raise ValueError("input does not match contract")
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError("input does not match contract")
            sub = spec.get("properties", {}).get(key)
            if sub is None:
                matches = [sub for pattern, sub in spec.get("patternProperties", {}).items()
                           if re.fullmatch(pattern, key)]
                if not matches and spec.get("additionalProperties") is False:
                    raise ValueError("input does not match contract")
                for sub in matches:
                    _check(item, sub)
            else:
                _check(item, sub)
    elif isinstance(value, list):
        for item in value:
            _check(item, spec["items"])
    elif isinstance(value, str):
        if "pattern" in spec and not re.fullmatch(spec["pattern"], value):
            raise ValueError("input does not match contract")
        if spec.get("format") == "date-time":
            instant(value)
    elif type(value) in (int, float):
        if "minimum" in spec and value < spec["minimum"]:
            raise ValueError("input does not match contract")
        if "exclusiveMinimum" in spec and value <= spec["exclusiveMinimum"]:
            raise ValueError("input does not match contract")


def validate(name, value):
    _check(value, CONTRACTS[name])
