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


class Categories(unittest.TestCase):
    def test_ma_m_prefix_car_category_and_log(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "oui.tsv")
            with open(p, "w") as f:
                f.write("781305\tSomeone Else\n781305A\tLeonardo SpA\n00B6B6\tFord Motor Company\n")
            alerts, log = [], os.path.join(d, "log.jsonl")
            r = Radar(OuiTable(p), rules(d, [
                {"label": "Leonardo", "vendor": "Leonardo", "log": True},
                {"label": "Ford", "vendor": "Ford Motor", "category": "car"},
                {"label": "Ford", "ssid": "^SYNC", "category": "car", "kind": "ap"}]),
                alerts.append, log_path=log)
            dev = r.seen({"kind": "client", "mac": "78:13:05:a1:22:33", "rssi": -60}, 0)
            self.assertEqual(dev.vendor, "Leonardo SpA")             # the longer prefix wins
            self.assertEqual([a["label"] for a in alerts], ["Leonardo"])
            with open(log) as f:
                self.assertEqual(json.loads(f.readline())["label"], "Leonardo")
            r.seen({"kind": "ap", "mac": "00:b6:b6:00:00:01", "rssi": -50}, 0)
            r.seen({"kind": "ap", "mac": "02:00:00:00:00:02", "rssi": -50, "name": "SYNC 1"}, 0)
            self.assertEqual(len(alerts), 1)                         # cars never alert
            self.assertEqual(r.snapshot(0)["count"], 1)              # hidden by default
            r.show_cars = True
            snap = r.snapshot(0)
            self.assertEqual((snap["count"], snap["cars"], snap["watched"]), (3, 2, 1))
            self.assertEqual(snap["devices"][0]["label"], "Leonardo")


    def test_log_is_capped(self):
        import glue.radar as radar_mod
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "oui.tsv")
            with open(p, "w") as f:
                f.write("781305A\tLeonardo SpA\n")
            log = os.path.join(d, "log.jsonl")
            with open(log, "w") as f:
                f.write("x" * radar_mod.LOG_MAX_BYTES)
            r = Radar(OuiTable(p), rules(d, [{"label": "Leonardo", "vendor": "Leonardo", "log": True}]),
                      lambda a: None, log_path=log)
            r.seen({"kind": "client", "mac": "78:13:05:a1:22:33", "rssi": -60}, 0)
            self.assertTrue(os.path.exists(log + ".1"))
            self.assertLess(os.path.getsize(log), 1000)


class Ignoring(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.r = Radar(OuiTable(None), rules(self.dir.name, [{"label": "Axon", "oui": "00:25:df"}]),
                       lambda a: None)
        self.saved = []
        self.r.on_ignored_change = lambda: self.saved.append(1)
        self.r.seen({"kind": "ble", "mac": "02:00:00:00:00:01", "rssi": -40, "name": "Kai's iPhone"}, 0)
        self.r.seen({"kind": "client", "mac": "02:00:00:00:00:02", "rssi": -50}, 0)
        self.r.seen({"kind": "client", "mac": "02:00:00:00:00:03", "rssi": -80}, 0)
        self.r.seen({"kind": "ap", "mac": "00:25:df:00:00:04", "rssi": -45}, 0)          # watched

    def macs(self):
        return sorted(d["mac"][-2:] for d in self.r.snapshot(0)["devices"])

    def test_ignore_one_by_address(self):
        self.assertTrue(self.r.ignore("client", "02:00:00:00:00:02"))
        self.assertEqual(self.macs(), ["01", "03", "04"])
        self.assertEqual(self.saved, [1])

    def test_a_name_survives_a_new_private_address(self):
        self.r.ignore("ble", "02:00:00:00:00:01")
        self.r.seen({"kind": "ble", "mac": "02:00:00:00:99:99", "rssi": -42, "name": "Kai's iPhone"}, 1)
        self.assertNotIn("99", self.macs())          # the phone came back under another address

    def test_watched_devices_are_never_ignored(self):
        self.assertFalse(self.r.ignore("ap", "00:25:df:00:00:04"))
        self.r.ignore_near()
        self.assertIn("04", self.macs())

    def test_ignore_near_takes_only_the_strong_ones(self):
        self.assertEqual(self.r.ignore_near(), 2)    # -40 and -50, not -80 (the watched one stays)
        self.assertEqual(self.macs(), ["03", "04"])

    def test_restore_and_clear(self):
        self.r.ignore_near()
        snap = self.r.snapshot(0)
        self.assertEqual(sorted(e["mac"][-2:] for e in snap["ignored"]), ["01", "02"])
        self.assertTrue(self.r.unignore("02:00:00:00:00:02"))
        self.assertEqual(self.macs(), ["02", "03", "04"])
        self.r.clear_ignored()
        self.assertEqual(self.macs(), ["01", "02", "03", "04"])

    def test_the_list_round_trips(self):
        self.r.ignore_near()
        fresh = Radar(OuiTable(None), [], lambda a: None)
        fresh.load_ignored(list(self.r.ignored.values()))
        fresh.load_ignored(fresh.ignored.values() and list(fresh.ignored.values()))
        self.assertEqual(sorted(fresh.ignored), sorted(self.r.ignored))
        fresh.load_ignored("junk")
        self.assertEqual(fresh.ignored, {})


class Hunting(unittest.TestCase):
    def test_beam_side_and_behind(self):
        r = Radar(OuiTable(None), [], lambda a: None)
        r.hunt_up = True
        for mac, main, dirr in (("00:00:00:00:00:01", -70, -60),    # 10 dB louder: in the beam
                                ("00:00:00:00:00:02", -70, -68),    # a bit louder: to the side
                                ("00:00:00:00:00:03", -70, -80)):   # quieter: behind
            r.seen({"kind": "ap", "mac": mac, "rssi": main}, 0)
            r.seen_dir({"kind": "ap", "mac": mac, "rssi": dirr}, 0)
        angles = {d["mac"][-1]: d["angle"] for d in r.snapshot(1)["devices"]}
        self.assertLessEqual(angles["1"], 20)
        self.assertTrue(60 < angles["2"] < 130)
        self.assertEqual(angles["3"], 180)

    def test_stale_and_hunt_only_devices(self):
        r = Radar(OuiTable(None), [], lambda a: None)
        r.hunt_up = True
        r.seen_dir({"kind": "ble", "mac": "00:00:00:00:00:09", "rssi": -60}, 0)
        d = r.snapshot(0)["devices"][0]
        self.assertIsNone(d["angle"])              # only the hunting node heard it: no comparison
        self.assertEqual(d["dir_rssi"], -60)
        r.seen({"kind": "ble", "mac": "00:00:00:00:00:09", "rssi": -66}, 1)
        self.assertIsNotNone(r.snapshot(1)["devices"][0]["angle"])
        self.assertIsNone(r.snapshot(30)["devices"][0]["angle"])       # readings too old

    def test_locked_device_first(self):
        r = Radar(OuiTable(None), [], lambda a: None)
        r.seen({"kind": "ap", "mac": "00:00:00:00:00:01", "rssi": -50}, 0)
        r.seen({"kind": "ap", "mac": "00:00:00:00:00:02", "rssi": -90}, 0)
        r.lock = ("ap", "00:00:00:00:00:02")
        snap = r.snapshot(0)
        self.assertEqual(snap["devices"][0]["mac"], "00:00:00:00:00:02")
        self.assertEqual(snap["hunt"]["lock"]["mac"], "00:00:00:00:00:02")


class HuntBaseline(unittest.TestCase):
    def test_older_omni_baseline_still_gives_an_angle(self):
        r = Radar(OuiTable(None), [], lambda a: None)
        r.hunt_up = True
        r.seen({"kind": "ap", "mac": "00:00:00:00:00:01", "rssi": -70}, 0)       # main heard it once
        for t in range(1, 25):                                                     # then only the hunt node
            r.seen_dir({"kind": "ap", "mac": "00:00:00:00:00:01", "rssi": -60}, t)
        d = r.snapshot(24)["devices"][0]
        self.assertIsNotNone(d["angle"])                                            # 24 s old baseline: fine
        self.assertLessEqual(d["angle"], 20)
        r.seen_dir({"kind": "ap", "mac": "00:00:00:00:00:01", "rssi": -60}, 40)
        self.assertIsNone(r.snapshot(40)["devices"][0]["angle"])                   # 40 s: too old
