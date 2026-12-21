import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import paramsentry as ps


def subnet(netuid=64, name="Chutes", **overrides):
    hp = {
        "commit_reveal_weights_enabled": True,
        "commit_reveal_period": 1,
        "tempo": 360,
        "immunity_period": 5000,
        "registration_allowed": True,
        "weights_rate_limit": "100",
        "alpha_low": 45875,
        "alpha_high": 58982,
        "owner_emission": 0.18,
        "miner_emission": 0.41,
        "validator_emission": 0.41,
        "max_validators": 64,
    }
    hp.update(overrides)
    return {"netuid": netuid, "name": name, "hyperparameters": hp}


def snap(*subnets):
    return {"subnets": list(subnets)}


class AuditTests(unittest.TestCase):
    def test_clean_config_no_high_findings(self):
        findings = ps.audit_subnet(subnet())
        self.assertFalse([f for f in findings if f["severity"] in ("high", "critical")])

    def test_commit_reveal_off_flagged(self):
        codes = [f["code"] for f in ps.audit_subnet(subnet(commit_reveal_weights_enabled=False))]
        self.assertIn("CR_OFF", codes)

    def test_immunity_must_exceed_reveal_lag(self):
        # period 3 x tempo 360 = 1080 > immunity 1000 -> official-docs violation
        f = ps.audit_subnet(subnet(commit_reveal_period=3, immunity_period=1000))
        self.assertIn("IMMUNITY_LT_REVEAL_LAG", [x["code"] for x in f])
        self.assertEqual([x for x in f if x["code"] == "IMMUNITY_LT_REVEAL_LAG"][0]["severity"], "high")

    def test_immunity_ok_when_above_lag(self):
        f = ps.audit_subnet(subnet(commit_reveal_period=3, immunity_period=5000))
        self.assertNotIn("IMMUNITY_LT_REVEAL_LAG", [x["code"] for x in f])

    def test_alpha_bounds_inverted(self):
        f = ps.audit_subnet(subnet(alpha_low=60000, alpha_high=50000))
        self.assertIn("ALPHA_BOUNDS_INVERTED", [x["code"] for x in f])

    def test_weights_rate_limit_above_tempo(self):
        f = ps.audit_subnet(subnet(weights_rate_limit="720"))
        self.assertIn("WEIGHTS_RATE_LIMIT_GT_TEMPO", [x["code"] for x in f])


class DiffTests(unittest.TestCase):
    def test_no_change(self):
        self.assertEqual(ps.diff_snapshots(snap(subnet()), snap(subnet())), [])

    def test_commit_reveal_turned_off_is_critical(self):
        changes = ps.diff_snapshots(
            snap(subnet()), snap(subnet(commit_reveal_weights_enabled=False)))
        self.assertEqual(len(changes), 1)
        self.assertEqual(changes[0]["severity"], "critical")
        self.assertIn("OFF", changes[0]["impact"])

    def test_immunity_shortened_is_high(self):
        changes = ps.diff_snapshots(
            snap(subnet()), snap(subnet(immunity_period=800)))
        self.assertEqual(changes[0]["severity"], "high")

    def test_unknown_field_defaults_low(self):
        changes = ps.diff_snapshots(
            snap(subnet()), snap(subnet(some_new_knob=7)))
        self.assertEqual(changes[0]["severity"], "low")

    def test_changes_sorted_by_severity(self):
        new = subnet(commit_reveal_weights_enabled=False, min_burn="1")
        old = subnet(min_burn="2")
        changes = ps.diff_snapshots(snap(old), snap(new))
        self.assertEqual(changes[0]["severity"], "critical")

    def test_hash_stable_and_sensitive(self):
        a, b = subnet(), subnet()
        self.assertEqual(ps.content_hash(a), ps.content_hash(b))
        b2 = copy.deepcopy(b)
        b2["hyperparameters"]["tempo"] = 361
        self.assertNotEqual(ps.content_hash(a), ps.content_hash(b2))


if __name__ == "__main__":
    unittest.main()
