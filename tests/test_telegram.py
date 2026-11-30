import tempfile
from pathlib import Path
import unittest
from unittest.mock import Mock

from ha_presence.telegram import RequestStore, TelegramNotifier, receive_reply


NOW = "2026-11-30T12:00:00Z"


class TelegramTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.path = Path(self.directory.name) / "private.sqlite"
        self.store = RequestStore(self.path)
        self.transport = Mock()
        self.transport.send_notice.return_value = {
            "ok": True, "result": {"message_id": 5, "chat": {"id": 123, "type": "private"}}}
        self.gate = Mock(return_value=True)
        self.sender = TelegramNotifier(chat_id=123, channel_alias="mobile", transport=self.transport,
                                       store=self.store, gate=self.gate)
        self.proposal = {"schema_version": 1, "decision": "notify", "channel": "mobile",
                         "execution_authorized": False, "valid_until": "2026-11-30T12:01:00Z",
                         "request_id": "fixture-1", "purpose": "protected_approval"}

    def tearDown(self):
        self.store.close()
        self.directory.cleanup()

    def send(self):
        return self.sender.send(self.proposal, now=NOW)

    def test_exact_gate_binding_and_acceptance_not_approval(self):
        receipt = self.send()
        payload = self.gate.call_args.args[0]
        chat, text = self.transport.send_notice.call_args.args
        self.assertEqual((payload["chat_id"], payload["text"]), (chat, text))
        self.assertIn("cannot approve", text)
        self.assertEqual(receipt["state"], "api_accepted")
        self.assertFalse(receipt["execution_authorized"])

    def test_denied_does_not_send_or_claim(self):
        self.gate.return_value = False
        with self.assertRaises(PermissionError):
            self.send()
        self.transport.send_notice.assert_not_called()
        self.gate.return_value = True
        self.assertEqual(self.send()["state"], "api_accepted")

    def test_dedup_survives_reopen(self):
        self.send()
        self.store.close()
        self.store = RequestStore(self.path)
        self.sender._store = self.store
        self.assertEqual(self.send()["state"], "api_accepted")
        self.assertEqual(self.transport.send_notice.call_count, 1)

    def test_network_timeout_never_retries(self):
        self.transport.send_notice.side_effect = TimeoutError("private token")
        self.assertEqual(self.send()["state"], "uncertain")
        self.assertEqual(self.send()["state"], "uncertain")
        self.assertEqual(self.transport.send_notice.call_count, 1)

    def test_same_request_cannot_change_purpose(self):
        self.send()
        self.proposal["purpose"] = "information"
        with self.assertRaises(ValueError):
            self.send()
        self.assertEqual(self.transport.send_notice.call_count, 1)

    def test_invalid_or_expired_proposals_never_send(self):
        for field, value in [("channel", "other"), ("valid_until", NOW),
                             ("execution_authorized", True), ("request_id", "private@example.invalid"),
                             ("decision", "defer")]:
            with self.subTest(field=field):
                original = self.proposal[field]
                self.proposal[field] = value
                with self.assertRaises(ValueError):
                    self.send()
                self.proposal[field] = original
        self.transport.send_notice.assert_not_called()

    def test_wrong_destination_response_is_uncertain(self):
        self.transport.send_notice.return_value["result"]["chat"]["id"] = 456
        self.assertEqual(self.send()["state"], "uncertain")


class ReplyTests(unittest.TestCase):
    def update(self):
        return {"update_id": 1, "message": {"from": {"id": 123, "is_bot": False},
                "chat": {"id": 123, "type": "private"}, "text": "yes"}}

    def receive(self, update, secret="fixture"):
        return receive_reply(update, presented_secret=secret, expected_secret="fixture", user_id=123, chat_id=123)

    def test_yes_is_untrusted_not_approval(self):
        value = self.receive(self.update())
        self.assertEqual(value["trust"], "untrusted_input")
        self.assertFalse(value["execution_authorized"])

    def test_wrong_secret_sender_group_forward(self):
        with self.assertRaises(PermissionError):
            self.receive(self.update(), "wrong")
        for change in [lambda m: m["from"].update(id=456),
                       lambda m: m["chat"].update(type="group"),
                       lambda m: m.update(forward_origin={}),
                       lambda m: m["from"].update(is_bot=True)]:
            value = self.update()
            change(value["message"])
            with self.assertRaises(PermissionError):
                self.receive(value)


if __name__ == "__main__":
    unittest.main()
