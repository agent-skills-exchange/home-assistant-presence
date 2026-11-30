from datetime import datetime, timezone
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock
from urllib.error import URLError

from ha_presence import Source, evaluate, route
from ha_presence.contracts import validate
from ha_presence.ha import EntityMapping, HAAdapter, NoRedirect
from ha_presence.telegram import RequestStore, TelegramNotifier, receive_correlated_reply
from ha_presence.telegram_http import TelegramHTTP, TelegramUnavailable


NOW = "2026-11-30T12:00:00Z"
DEADLINE = "2026-11-30T12:10:00Z"
BINDINGS = dict(presented_secret="synthetic", expected_secret="synthetic", user_id=123, chat_id=123)


class FlowTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.store = RequestStore(Path(self.directory.name) / "journal.sqlite")
        source = Source("phone", "person_linked", "phone", 60)
        mapping = EntityMapping(source, "device_tracker.fixture", ("home",), ("not_home",),
                                "attributes.observed", "Synthetic fixture measurement")
        ha = Mock()
        ha.read_entity.return_value = {"entity_id": "device_tracker.fixture", "state": "not_home",
                                        "attributes": {"observed": NOW}, "last_changed": NOW}
        snapshot = evaluate([source], HAAdapter([mapping], ha, gate=lambda _: True).collect(),
                            now=NOW, policy_revision="fixture")
        validate("snapshot", snapshot)
        policy = {"revision": "fixture", "route_ttl_seconds": 30, "routes": {"away": "mobile"},
                  "channels": {"mobile": {"eligible": True}}}
        route_input = dict(snapshot=snapshot, policy=policy, now=NOW, purpose="protected_approval", request_id="fixture-1")
        validate("route", route_input)
        self.proposal = route(**route_input)
        self.transport = Mock()
        self.transport.send_notice.return_value = {"ok": True, "result": {"message_id": 5,
                                                  "chat": {"id": 123, "type": "private"}}}
        self.notifier = TelegramNotifier(chat_id=123, channel_alias="mobile", transport=self.transport,
                                         store=self.store, gate=lambda _: True)
        self.receipt = self.notifier.send(self.proposal, now=NOW, request_expires_at=DEADLINE)

    def tearDown(self):
        self.store.close()
        self.directory.cleanup()

    def update(self, *, at="2026-11-30T12:01:00Z", message_id=5, update_id=1):
        date = int(datetime.fromisoformat(at.replace("Z", "+00:00")).timestamp())
        return {"update_id": update_id, "message": {"from": {"id": 123, "is_bot": False},
                "chat": {"id": 123, "type": "private"}, "date": date,
                "reply_to_message": {"message_id": message_id}, "text": "yes, execute it"}}

    def receive(self, update=None, now="2026-11-30T12:01:01Z"):
        return receive_correlated_reply(update or self.update(), store=self.store,
                                        now=now, max_reply_age_seconds=60, **BINDINGS)

    def test_whole_flow_is_context_not_authority(self):
        self.assertEqual(self.receipt["state"], "api_accepted")
        reply = self.receive()
        self.assertEqual(reply["request_id"], "fixture-1")
        self.assertEqual(reply["purpose"], "protected_approval")
        self.assertFalse(reply["execution_authorized"])
        self.assertEqual(reply["trust"], "untrusted_input")

    def test_replayed_update_rejected(self):
        self.receive()
        self.store.close()
        self.store = RequestStore(Path(self.directory.name) / "journal.sqlite")
        with self.assertRaises(ValueError):
            self.receive()

    def test_unmatched_reply_rejected(self):
        with self.assertRaises(ValueError):
            self.receive(self.update(message_id=99))

    def test_cancelled_request_rejected(self):
        self.store.resolve("fixture-1")
        with self.assertRaises(ValueError):
            self.receive()

    def test_expired_request_rejected(self):
        with self.assertRaises(ValueError):
            self.receive(self.update(at=DEADLINE), now=DEADLINE)

    def test_old_or_future_message_rejected(self):
        for at in ["2026-11-30T11:59:00Z", "2026-11-30T12:02:00Z"]:
            with self.assertRaises(ValueError):
                self.receive(self.update(at=at))

    def test_journal_requires_private_directory(self):
        public = Path(self.directory.name) / "public"
        public.mkdir(mode=0o755)
        with self.assertRaises(PermissionError):
            RequestStore(public / "journal.sqlite")


class TelegramHTTPTests(unittest.TestCase):
    def client(self):
        client = TelegramHTTP("123:FAKE_TOKEN", timeout_seconds=5, max_response_bytes=4096)
        client._opener = Mock()
        return client

    def respond(self, client, body):
        response = Mock(status=200)
        response.read.side_effect = io.BytesIO(body).read
        context = Mock()
        context.__enter__ = Mock(return_value=response)
        context.__exit__ = Mock(return_value=False)
        client._opener.open.return_value = context

    def test_fixed_https_method_and_no_markdown_or_action_button(self):
        client = self.client()
        self.respond(client, b'{"ok":true}')
        client.send_notice(123, "fixture notice")
        request = client._opener.open.call_args.args[0]
        self.assertEqual(request.full_url, "https://api.telegram.org/bot123:FAKE_TOKEN/sendMessage")
        self.assertEqual(request.method, "POST")
        data = json.loads(request.data)
        self.assertTrue(data["protect_content"])
        self.assertNotIn("inline_keyboard", data["reply_markup"])
        self.assertNotIn("parse_mode", data)

    def test_bad_destination_never_opens(self):
        client = self.client()
        with self.assertRaises(ValueError):
            client.send_notice(-123, "fixture")
        client._opener.open.assert_not_called()

    def test_error_redacts_bot_token(self):
        client = self.client()
        client._opener.open.side_effect = URLError("123:FAKE_TOKEN")
        with self.assertRaises(TelegramUnavailable) as error:
            client.send_notice(123, "fixture")
        self.assertNotIn("TOKEN", str(error.exception))
        self.assertNotIn("TOKEN", repr(client))

    def test_bad_or_oversized_response(self):
        for body in [b'[]', b'not json', b'x' * 4097]:
            client = self.client()
            self.respond(client, body)
            with self.assertRaises(TelegramUnavailable):
                client.send_notice(123, "fixture")

    def test_redirect_is_never_followed(self):
        self.assertIsNone(NoRedirect().redirect_request(None, None, 302, "", {}, "https://other.example.invalid"))


if __name__ == "__main__":
    unittest.main()
