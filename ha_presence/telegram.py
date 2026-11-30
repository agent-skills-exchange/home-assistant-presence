"""Private-chat notification boundary. No protected action execution."""

import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import sqlite3

from .core import instant, seconds, timestamp
from datetime import datetime, timedelta, timezone


class RequestStore:
    """Private persistent deduplication journal. Keep outside the public package.

    The deployment must protect this database and its parent directory with
    owner-only access. An uncertain attempt is never automatically retried.
    """

    def __init__(self, path):
        path = Path(path)
        if os.name == "posix":
            # Owner-only parent excludes path replacement by other local users.
            if path.parent.stat().st_mode & 0o077:
                raise PermissionError("private journal directory must be owner-only")
            fd = os.open(path, os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0), 0o600)
            try:
                if os.fstat(fd).st_mode & 0o077:
                    raise PermissionError("private journal must be owner-only")
            finally:
                os.close(fd)
        self._db = sqlite3.connect(path)
        self._db.execute("CREATE TABLE IF NOT EXISTS notices (id TEXT PRIMARY KEY, digest TEXT NOT NULL, state TEXT NOT NULL)")
        self._db.execute("CREATE TABLE IF NOT EXISTS notice_meta (id TEXT PRIMARY KEY, message_id INTEGER UNIQUE, issued_at TEXT NOT NULL, expires_at TEXT NOT NULL, purpose TEXT NOT NULL, status TEXT NOT NULL)")
        self._db.execute("CREATE TABLE IF NOT EXISTS incoming (update_id INTEGER PRIMARY KEY)")
        self._db.commit()

    def claim(self, request_id, digest):
        try:
            with self._db:
                self._db.execute("INSERT INTO notices VALUES (?, ?, 'uncertain')", (request_id, digest))
            return "new"
        except sqlite3.IntegrityError:
            old_digest, state = self._db.execute("SELECT digest, state FROM notices WHERE id=?", (request_id,)).fetchone()
            if not hmac.compare_digest(old_digest, digest):
                raise ValueError("request id already bound to another notice") from None
            return state

    def accepted(self, request_id, *, message_id, issued_at, expires_at, purpose):
        with self._db:
            self._db.execute("INSERT INTO notice_meta VALUES (?, ?, ?, ?, ?, 'pending')",
                             (request_id, message_id, issued_at, expires_at, purpose))
            self._db.execute("UPDATE notices SET state='api_accepted' WHERE id=?", (request_id,))

    def resolve(self, request_id):
        """Cancel further replies after trusted host resolves/cancels the request."""
        with self._db:
            self._db.execute("UPDATE notice_meta SET status='resolved' WHERE id=?", (request_id,))

    def correlate(self, *, message_id, update_id, sent_at, now):
        with self._db:
            row = self._db.execute("SELECT id, issued_at, expires_at, purpose, status FROM notice_meta WHERE message_id=?", (message_id,)).fetchone()
            if row is None:
                raise ValueError("reply does not match a known notice")
            request_id, issued, expires, purpose, status = row
            if status != "pending" or not (instant(issued) <= sent_at <= now < instant(expires)):
                raise ValueError("request is not pending or reply is stale")
            try:
                self._db.execute("INSERT INTO incoming VALUES (?)", (update_id,))
            except sqlite3.IntegrityError:
                raise ValueError("replayed update") from None
        return request_id, purpose

    def close(self):
        self._db.close()


class TelegramNotifier:
    """Fixed minimal notices, explicit live gate, injected send transport.

    transport.send_notice(chat_id, text) must use authenticated Telegram HTTPS
    and return a decoded Bot API sendMessage result. The core deliberately has
    no bot token resolver or default network transport. gate receives the exact
    send payload, and must perform the harness's current authority checks.
    """

    def __init__(self, *, chat_id, channel_alias, transport, store, gate):
        if type(chat_id) is not int or chat_id <= 0:
            raise ValueError("private chat id required")
        if not isinstance(channel_alias, str) or not re.fullmatch(r"[a-z][a-z0-9_-]{0,47}", channel_alias):
            raise ValueError("opaque channel alias required")
        if not callable(gate):
            raise ValueError("live authority integration required")
        self._chat, self._alias = chat_id, channel_alias
        self._transport, self._store, self._gate = transport, store, gate

    def send(self, proposal, *, now, request_expires_at=None):
        now = instant(now)
        if (proposal.get("schema_version") != 1 or proposal.get("decision") != "notify"
                or proposal.get("channel") != self._alias
                or proposal.get("execution_authorized") is not False):
            raise ValueError("invalid route proposal")
        try:
            fresh = instant(proposal["valid_until"]) > now
        except (KeyError, ValueError, TypeError):
            fresh = False
        if not fresh:
            raise ValueError("expired route proposal")
        deadline = instant(request_expires_at or proposal["valid_until"])
        if deadline <= now:
            raise ValueError("request expired")
        request_id = proposal.get("request_id")
        if not isinstance(request_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", request_id):
            raise ValueError("opaque request id required")
        purpose = proposal.get("purpose")
        templates = {
            "information": "There is an information request in your trusted harness.",
            "agreement": "There is a decision request in your trusted harness.",
            "protected_approval": "An action needs approval. Use your trusted approval interface; a Telegram reply cannot approve it.",
        }
        if purpose not in templates:
            raise ValueError("unsupported purpose")
        text = templates[purpose] + " Reference: " + request_id
        # Include destination and exact content in the gate binding. Do not log it.
        payload = {"operation": "telegram.send_notice", "chat_id": self._chat,
                   "text": text, "request_id": request_id, "purpose": purpose,
                   "request_expires_at": timestamp(deadline)}
        try:
            permitted = self._gate(dict(payload)) is True
        except Exception:
            permitted = False
        if not permitted:
            raise PermissionError("notification not authorised")
        digest = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        state = self._store.claim(request_id, digest)
        receipt = {"request_id": request_id, "state": state,
                   "execution_authorized": False}
        if state != "new":
            return receipt
        # Claim committed before crossing the network boundary. No retry on failure.
        try:
            response = self._transport.send_notice(self._chat, text)
            result = response.get("result", {})
            valid = (response.get("ok") is True and
                     result.get("chat", {}).get("id") == self._chat and
                     result.get("chat", {}).get("type") == "private" and
                     type(result.get("message_id")) is int)
            if valid:
                self._store.accepted(request_id, message_id=result["message_id"],
                                     issued_at=timestamp(now.replace(microsecond=0)), expires_at=timestamp(deadline),
                                     purpose=purpose)
                receipt["state"] = "api_accepted"
            else:
                receipt["state"] = "uncertain"
        except Exception:
            # This can include acceptance followed by a lost HTTP response or a
            # database error. Preserve uncertain, never expose secrets or retry.
            receipt["state"] = "uncertain"
        return receipt


def receive_reply(update, *, presented_secret, expected_secret, user_id, chat_id):
    """Extract untrusted private text, never an agreement/approval verdict.

    The host must use the actual authenticated webhook header for presented_secret,
    bound request size/time limits, validate the HTTPS origin, deduplicate update
    IDs and correlate a reply to an outstanding request before further processing.
    This is parsing only; no listener, account lookup or action is activated.
    """
    if (not isinstance(expected_secret, str) or not expected_secret or
            not isinstance(presented_secret, str) or
            not hmac.compare_digest(presented_secret.encode(), expected_secret.encode())):
        raise PermissionError("unauthenticated update")
    if type(user_id) is not int or user_id <= 0 or type(chat_id) is not int or chat_id <= 0:
        raise ValueError("private sender and chat binding required")
    try:
        message = update["message"]
        if (type(message["from"]["id"]) is not int or type(message["chat"]["id"]) is not int
                or message["from"]["id"] != user_id or message["chat"]["id"] != chat_id
                or message["chat"]["type"] != "private" or message["from"].get("is_bot") is not False
                or any(k in message for k in ("forward_origin", "forward_from", "sender_chat"))):
            raise PermissionError("unpermitted sender or chat")
        text = message["text"]
        if not isinstance(text, str) or type(update["update_id"]) is not int:
            raise ValueError("invalid update")
        return {"update_id": update["update_id"], "text": text,
                "trust": "untrusted_input", "execution_authorized": False}
    except (KeyError, TypeError):
        raise ValueError("invalid update") from None


def receive_correlated_reply(update, *, store, now, max_reply_age_seconds, **bindings):
    """Authenticate, match pending notice and reject replay; still untrusted input.

    now is the trusted server clock, not a sender-supplied timestamp. max reply age
    is private installation policy. The request deadline is bound to the exact
    send gate payload; it may be longer than the short-lived route proposal.
    """
    parsed = receive_reply(update, **bindings)
    now = instant(now)
    seconds(max_reply_age_seconds, positive=True)
    try:
        message = update["message"]
        message_id = message["reply_to_message"]["message_id"]
        date = message["date"]
        if type(message_id) is not int or type(date) is not int:
            raise ValueError("invalid reply correlation")
        sent_at = datetime.fromtimestamp(date, timezone.utc)
        if not now - timedelta(seconds=max_reply_age_seconds) <= sent_at <= now:
            raise ValueError("reply outside accepted time window")
    except (KeyError, TypeError, OverflowError, OSError):
        raise ValueError("invalid reply correlation") from None
    request_id, purpose = store.correlate(message_id=message_id, update_id=parsed["update_id"],
                                          sent_at=sent_at, now=now)
    parsed.update(request_id=request_id, purpose=purpose)
    return parsed
