"""Opt-in Telegram Bot API transport. Fixed HTTPS origin and method only."""

import json
import re
import ssl
from urllib.error import HTTPError, URLError
from urllib.request import HTTPSHandler, Request, build_opener

from .core import seconds
from .ha import NoRedirect


class TelegramUnavailable(Exception):
    """Redacted transport failure; send outcome may be uncertain."""


class TelegramHTTP:
    def __init__(self, token, *, timeout_seconds, max_response_bytes):
        if not isinstance(token, str) or not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", token):
            raise ValueError("invalid bot credential format")
        seconds(timeout_seconds, positive=True)
        if type(max_response_bytes) is not int or max_response_bytes <= 0:
            raise ValueError("positive response byte limit required")
        self._url = "https://api.telegram.org/bot" + token + "/sendMessage"
        self._timeout, self._limit = timeout_seconds, max_response_bytes
        self._opener = build_opener(NoRedirect(), HTTPSHandler(context=ssl.create_default_context()))

    def __repr__(self):
        return "TelegramHTTP(<private>)"

    def send_notice(self, chat_id, text):
        if type(chat_id) is not int or chat_id <= 0 or not isinstance(text, str) or not text:
            raise ValueError("private destination and text required")
        # ForceReply establishes a user-visible reply target, not approval consent.
        body = json.dumps({"chat_id": chat_id, "text": text, "protect_content": True,
                           "reply_markup": {"force_reply": True, "selective": True}}).encode()
        request = Request(self._url, data=body, method="POST",
                          headers={"Content-Type": "application/json", "Accept": "application/json"})
        try:
            with self._opener.open(request, timeout=self._timeout) as response:
                if response.status != 200:
                    raise TelegramUnavailable("Telegram send outcome uncertain")
                raw = response.read(self._limit + 1)
                if len(raw) > self._limit:
                    raise TelegramUnavailable("Telegram response exceeds configured limit")
                value = json.loads(raw)
                if not isinstance(value, dict):
                    raise TelegramUnavailable("Telegram response invalid")
                return value
        except (HTTPError, URLError, OSError, ValueError, UnicodeError):
            raise TelegramUnavailable("Telegram send outcome uncertain") from None
