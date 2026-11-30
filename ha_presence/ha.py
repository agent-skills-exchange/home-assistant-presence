"""Named-entity HA access. No discovery, history, services or subscriptions."""

from dataclasses import dataclass, field
import json
import re
import ssl
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPSHandler, HTTPRedirectHandler, Request, build_opener

from .core import Observation, Source


class HAUnavailable(Exception):
    """Redacted error; intentionally excludes URLs, tokens and response bodies."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class EntityHTTP:
    """Private credential holder with a GET-only, single-entity interface.

    Construction does not connect. Caller must supply authorised credentials and
    permission before use. HTTPS only; redirects are rejected. The caller chooses
    an installation-appropriate timeout and entity-response byte bound, which is
    an input resource limit, not a statement about HA's protocol maximum.
    """

    def __init__(self, base_url, token, *, timeout_seconds, max_response_bytes):
        try:
            parsed = urlsplit(base_url)
            valid = (parsed.scheme == "https" and parsed.hostname and
                     not parsed.username and not parsed.password and
                     not parsed.query and not parsed.fragment and
                     parsed.path in {"", "/"})
            _ = parsed.port
        except (ValueError, TypeError):
            valid = False
        if not valid:
            raise ValueError("HTTPS origin without credentials, query or path required")
        if not isinstance(token, str) or not token or any(c.isspace() for c in token):
            raise ValueError("invalid credential")
        from .core import seconds
        seconds(timeout_seconds, positive=True)
        if type(max_response_bytes) is not int or max_response_bytes <= 0:
            raise ValueError("positive response byte limit required")
        self._base = base_url.rstrip("/")
        self._token = token
        self._timeout = timeout_seconds
        self._limit = max_response_bytes
        self._opener = build_opener(NoRedirect(), HTTPSHandler(context=ssl.create_default_context()))

    def __repr__(self):
        return "EntityHTTP(<private>)"

    def read_entity(self, entity_id):
        if not isinstance(entity_id, str) or not re.fullmatch(r"[a-z_]+\.[a-z0-9_]+", entity_id):
            raise ValueError("invalid entity identifier")
        req = Request(self._base + "/api/states/" + entity_id,
                      headers={"Authorization": "Bearer " + self._token,
                               "Accept": "application/json"}, method="GET")
        try:
            with self._opener.open(req, timeout=self._timeout) as response:
                if response.status != 200:
                    raise HAUnavailable("HA entity read failed")
                raw = response.read(self._limit + 1)
                if len(raw) > self._limit:
                    raise HAUnavailable("HA entity response exceeds configured limit")
                value = json.loads(raw)
                if not isinstance(value, dict):
                    raise HAUnavailable("HA entity response invalid")
                return value
        except (HTTPError, URLError, OSError, ValueError, UnicodeError):
            raise HAUnavailable("HA entity read failed") from None


@dataclass(frozen=True)
class EntityMapping:
    source: Source
    entity_id: str = field(repr=False)
    present_states: tuple[str, ...] = field(repr=False)
    away_states: tuple[str, ...] = field(repr=False)
    observation_field: str
    semantics_note: str = field(repr=False)

    def __post_init__(self):
        if not re.fullmatch(r"(?:person|device_tracker|binary_sensor)\.[a-z0-9_]+", self.entity_id):
            raise ValueError("unsupported entity identifier")
        if not self.semantics_note.strip():
            raise ValueError("documented observation timestamp semantics required")
        # Cache updates and state-change times cannot establish measurement freshness.
        if self.observation_field != "last_reported" and not re.fullmatch(
            r"attributes\.[a-z_][a-z0-9_]*", self.observation_field
        ):
            raise ValueError("explicit measurement/liveness field required")
        if not isinstance(self.present_states, tuple) or not isinstance(self.away_states, tuple):
            raise ValueError("immutable state mappings required")
        all_states = self.present_states + self.away_states
        if not all_states or any(not isinstance(s, str) or not s for s in all_states):
            raise ValueError("explicit state mapping required")
        if len(set(all_states)) != len(all_states) or {"unknown", "unavailable"} & set(all_states):
            raise ValueError("ambiguous or unavailable state mapping")
        if self.source.kind == "person_linked" and self.entity_id.startswith("binary_sensor."):
            raise ValueError("anonymous binary occupancy cannot identify a person")


class HAAdapter:
    """An injected transport and mandatory live authority check.

    gate must validate the installation's applicable live authorisation for the
    exact tuple of entity IDs before each collection. It must return True, not a
    cached verdict or a truthy object. No default allow gate exists. This callback
    is an integration boundary, not an implemented cryptographic verifier.
    """

    def __init__(self, mappings, transport, *, gate):
        self._mappings = tuple(mappings)
        keys = [m.source.key for m in self._mappings]
        entities = [m.entity_id for m in self._mappings]
        if not keys or len(set(keys)) != len(keys) or len(set(entities)) != len(entities):
            raise ValueError("nonempty unique entity and source mappings required")
        if not callable(gate):
            raise ValueError("authority integration required")
        self._transport, self._gate = transport, gate

    def collect(self):
        permitted = tuple(m.entity_id for m in self._mappings)
        try:
            authorised = self._gate(permitted) is True
        except Exception:
            authorised = False
        if not authorised:
            raise PermissionError("HA read not authorised")
        observations = []
        for mapping in self._mappings:
            state, observed, stable = "unknown", "", ""
            try:
                raw = self._transport.read_entity(mapping.entity_id)
                if not isinstance(raw, dict) or raw.get("entity_id") != mapping.entity_id:
                    raise HAUnavailable("HA entity mismatch")
                raw_state = raw.get("state")
                if raw_state in mapping.present_states:
                    state = "present"
                elif raw_state in mapping.away_states:
                    state = "away"
                if mapping.observation_field == "last_reported":
                    observed = raw.get("last_reported", "")
                else:
                    attributes = raw.get("attributes", {})
                    observed = attributes.get(mapping.observation_field.split(".")[1], "")
                stable = raw.get("last_changed", "")
                # Never return attribute objects or arbitrary HA strings downstream.
                from .core import instant, timestamp
                observed, stable = timestamp(instant(observed)), timestamp(instant(stable))
            except (HAUnavailable, ValueError, TypeError, AttributeError, OverflowError):
                state, observed, stable = "unknown", "", ""
            observations.append(Observation(mapping.source.key, state, observed, stable))
        return observations
