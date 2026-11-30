import json
import subprocess
import sys
import unittest

from ha_presence import Observation, Source, evaluate, route


NOW = "2026-11-30T12:00:00Z"


class PresenceTests(unittest.TestCase):
    def source(self, key="phone", kind="person_linked", group="phone", age=60, dwell=0):
        return Source(key, kind, group, age, dwell)

    def obs(self, key="phone", state="present", observed=NOW, stable=NOW):
        return Observation(key, state, observed, stable)

    def run_eval(self, sources=None, observations=None):
        return evaluate(sources or [self.source()], observations or [], now=NOW,
                        policy_revision="fixture")

    def test_present_and_no_private_ids(self):
        result = self.run_eval(observations=[self.obs()])
        self.assertEqual(result["presence"], "present")
        self.assertEqual(result["availability"], "unknown")
        self.assertNotIn("phone", json.dumps(result))

    def test_away(self):
        self.assertEqual(self.run_eval(observations=[self.obs(state="away")])["presence"], "away")

    def test_missing(self):
        self.assertEqual(self.run_eval()["presence"], "unknown")

    def test_stale_at_exact_expiry(self):
        result = self.run_eval(observations=[self.obs(observed="2026-11-30T11:59:00Z", stable="2026-11-30T11:58:00Z")])
        self.assertEqual(result["presence"], "unknown")
        self.assertIsNone(result["valid_until"])

    def test_future_and_naive_and_reversed_timestamps(self):
        for observed, stable in [("2026-11-30T12:01:00Z", NOW),
                                 ("2026-11-30T12:00:00", NOW),
                                 (NOW, "2026-11-30T12:01:00Z")]:
            with self.subTest(observed=observed, stable=stable):
                self.assertEqual(self.run_eval(observations=[self.obs(observed=observed, stable=stable)])["presence"], "unknown")

    def test_occupancy_not_identity(self):
        self.assertEqual(self.run_eval([self.source(kind="occupancy")], [self.obs()])["presence"], "unknown")

    def test_away_and_someone_home_are_not_conflict(self):
        result = self.run_eval([self.source(), self.source("room", "occupancy", "room")],
                               [self.obs(state="away"), self.obs("room")])
        self.assertEqual(result["presence"], "away")

    def test_conflict(self):
        result = self.run_eval([self.source(), self.source("watch", group="watch")],
                               [self.obs(), self.obs("watch", "away")])
        self.assertEqual(result["quality"], "conflicting")
        self.assertEqual(result["presence"], "unknown")

    def test_independent_groups(self):
        for group, expected in [("phone", "single_source"), ("watch", "corroborated")]:
            result = self.run_eval([self.source(), self.source("other", group=group)],
                                   [self.obs(), self.obs("other")])
            self.assertEqual(result["quality"], expected)

    def test_dwell(self):
        result = self.run_eval([self.source(dwell=30)], [self.obs()])
        self.assertEqual(result["presence"], "unknown")
        self.assertIn("TRANSITION_PENDING", result["reason_codes"])

    def test_unsettled_person_signal_does_not_reveal_other_signal_as_truth(self):
        result = self.run_eval([self.source(), self.source("watch", group="watch", dwell=30)],
                               [self.obs(), self.obs("watch", "away")])
        self.assertEqual(result["presence"], "unknown")
        self.assertIsNone(result["valid_until"])

    def test_duplicates_and_unpermitted(self):
        for sources, observations in [([self.source()], [self.obs(), self.obs()]),
                                       ([self.source(), self.source()], []),
                                       ([self.source()], [self.obs("secret")])]:
            with self.assertRaises(ValueError):
                self.run_eval(sources, observations)

    def test_invalid_durations(self):
        for age in [-1, 0, float("nan"), float("inf"), True]:
            with self.assertRaises(ValueError):
                self.source(age=age)


class RouteTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = evaluate([Source("p", "person_linked", "p", 60)],
                                 [Observation("p", "away", NOW, NOW)], now=NOW,
                                 policy_revision="presence-fixture")
        self.policy = {"revision": "routes-fixture", "route_ttl_seconds": 30,
                       "routes": {"away": "mobile", "present": "desktop"},
                       "channels": {"mobile": {"eligible": True},
                                    "desktop": {"eligible": True}}}

    def call(self, **kwargs):
        return route(self.snapshot, self.policy, now=kwargs.pop("now", NOW),
                     purpose=kwargs.pop("purpose", "information"), request_id="test-1", **kwargs)

    def test_simulated_only_for_all_purposes(self):
        for purpose in ["information", "agreement", "protected_approval"]:
            result = self.call(purpose=purpose)
            self.assertEqual(result["channel"], "mobile")
            self.assertTrue(result["simulated"])
            self.assertFalse(result["execution_authorized"])

    def test_expiry_never_implies_away(self):
        self.assertEqual(self.call(now="2026-11-30T12:01:00Z")["decision"], "defer")

    def test_explicit_unknown_fallback(self):
        self.policy["routes"]["unknown"] = "mobile"
        self.assertEqual(self.call(now="2026-11-30T12:01:00Z")["channel"], "mobile")

    def test_dnd_and_expired_dnd(self):
        self.assertEqual(self.call(availability="do_not_disturb", preference_expires_at="2026-11-30T12:01:00Z")["decision"], "defer")
        self.assertEqual(self.call(availability="do_not_disturb", preference_expires_at=NOW)["decision"], "notify")

    def test_no_sensitive_content_on_unapproved_channel(self):
        self.assertEqual(self.call(sensitivity="sensitive")["decision"], "defer")

    def test_channel_failure(self):
        self.policy["channels"]["mobile"]["eligible"] = False
        self.assertEqual(self.call()["decision"], "unavailable")

    def test_private_address_cannot_be_alias(self):
        self.policy["routes"]["away"] = "somebody@example.invalid"
        with self.assertRaises(ValueError):
            self.call()

    def test_route_expires_before_evidence(self):
        self.assertEqual(self.call(now="2026-11-30T12:00:50Z")["valid_until"], "2026-11-30T12:01:00Z")

    def test_bad_snapshot_does_not_route_as_present(self):
        for value in [None, "invalid"]:
            self.snapshot["valid_until"] = value
            self.assertEqual(self.call()["decision"], "defer")

    def test_cli_errors_redacted(self):
        result = subprocess.run([sys.executable, "-m", "ha_presence.cli", "evaluate"],
                                input='{"secret": "PRIVATE-FIXTURE"}', text=True,
                                capture_output=True)
        self.assertEqual(result.returncode, 2)
        self.assertNotIn("PRIVATE-FIXTURE", result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
