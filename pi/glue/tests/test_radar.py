import json
import os
import tempfile
import unittest

from glue.radar import OuiTable, Radar, load_rules, randomized, COOLDOWN


def table(d):
    p = os.path.join(d, "oui.tsv")
    with open(p, "w") as f:
        f.write("# comment\n0030AA\tAxon Enterprise, Inc.\n00B1B1\tApple, Inc.\n")
    return OuiTable(p)


def rules(d, rs):
    p = os.path.join(d, "watch.json")
    with open(p, "w") as f:
        json.dump({"rules": rs}, f)
    return load_rules(p)


class Radar_(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.alerts = []
        self.r = Radar(table(self.dir.name), rules(self.dir.name, [
            {"label": "Axon", "vendor": "Axon"},
            {"label": "Flock", "ssid": "^flock-"},
            {"label": "Tag", "kind": "ble", "mfg": 76, "ble_name": "^never$"},
            {"bad": "rule"}]), self.alerts.append)

    def tearDown(self):
        self.dir.cleanup()

    def seen(self, mac, rssi, now, kind="ap", **kw):
        return self.r.seen({"t": "seen", "kind": kind, "mac": mac, "rssi": rssi, **kw}, now)

    def test_vendor_and_private_macs(self):
        self.assertTrue(randomized("da:00:00:00:00:01"))
        self.assertFalse(randomized("00:30:aa:00:00:01"))
        d = self.seen("00:30:AA:01:02:03", -60, 0)
        self.assertEqual(d.vendor, "Axon Enterprise, Inc.")
        self.assertEqual(self.seen("da:30:aa:01:02:03", -60, 0).vendor, "")   # private: no maker

    def test_alert_once_per_cooldown_and_only_strong_enough(self):
        self.seen("00:30:aa:01:02:03", -95, 0)
        self.assertEqual(self.alerts, [])                    # watched, too weak to alert
        self.seen("00:30:aa:01:02:03", -60, 11)
        self.assertEqual([a["label"] for a in self.alerts], ["Axon"])
        self.seen("00:30:aa:01:02:03", -50, 20)
        self.assertEqual(len(self.alerts), 1)                # cooling down
        self.seen("00:30:aa:01:02:03", -50, 20 + COOLDOWN)
        self.assertEqual(len(self.alerts), 2)

    def test_ssid_and_mfg_rules(self):
        self.seen("00:11:22:33:44:55", -60, 0, name="Flock-A1B2")
        self.seen("00:11:22:33:44:66", -60, 0, kind="ble", mfg=76)
        self.assertEqual(sorted(a["label"] for a in self.alerts), ["Flock", "Tag"])

    def test_alerts_off_still_labels(self):
        self.r.alerts_on = False
        d = self.seen("00:30:aa:01:02:03", -60, 0)
        self.assertEqual(d.label, "Axon")
        self.assertEqual(self.alerts, [])

    def test_trend_expire_and_snapshot(self):
        for i in range(10):
            self.seen("00:b1:b1:00:00:01", -90 + i * 3, i)
        snap = self.r.snapshot(9)
        self.assertGreater(snap["devices"][0]["trend"], 0)
        self.seen("00:30:aa:00:00:09", -70, 9)
        self.assertEqual(self.r.snapshot(9)["devices"][0]["label"], "Axon")   # watched first
        self.r.expire(9 + 1000)
        self.assertEqual(self.r.snapshot(1009)["count"], 0)

    def test_bad_input_ignored(self):
        self.assertIsNone(self.seen("nope", -60, 0))
        self.assertIsNone(self.r.seen({"kind": "ap", "mac": "00:11:22:33:44:55"}, 0))


if __name__ == "__main__":
    unittest.main()
