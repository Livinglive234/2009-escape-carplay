import os
import tempfile
import unittest

from glue.phones import CONNECT_TIMEOUT, INRANGE_TIMEOUT, Phone, PhonePolicy, PhoneStore

A, B, C = "AA:00:00:00:00:01", "AA:00:00:00:00:02", "AA:00:00:00:00:03"


def policy(*phones):
    return PhonePolicy(phones=[Phone(a, n, auto) for a, n, auto in phones])


def online(p, inrange, now=0.0):
    """Dongle comes online and answers inrange; returns the commands after the answer."""
    assert ("inrange", {}) in p.on_event({"event": "dongle", "online": True}, now)
    return p.on_event({"event": "inrange", "addresses": inrange}, now)


class Policy(unittest.TestCase):
    def test_connects_highest_priority_in_range(self):
        p = policy((A, "Mine", True), (B, "Theirs", True))
        self.assertEqual(online(p, [B, A]), [("connect", {"address": A})])

    def test_skips_autoconnect_off_and_out_of_range(self):
        p = policy((A, "Off", False), (B, "Away", True), (C, "Here", True))
        self.assertEqual(online(p, [A, C]), [("connect", {"address": C})])

    def test_next_on_failure_and_timeout(self):
        p = policy((A, "1", True), (B, "2", True), (C, "3", True))
        online(p, [A, B, C])
        self.assertEqual(p.on_event({"event": "control", "name": "device-not-found"}, 1),
                         [("connect", {"address": B})])
        self.assertEqual(p.tick(1 + CONNECT_TIMEOUT), [("connect", {"address": C})])
        self.assertEqual(p.on_event({"event": "control", "name": "connect-failed"}, 50), [])
        self.assertIsNone(p.attempt)

    def test_no_inrange_answer_tries_everyone(self):
        p = policy((A, "1", True), (B, "2", True))
        p.on_event({"event": "dongle", "online": True}, 0)
        self.assertEqual(p.tick(INRANGE_TIMEOUT), [("connect", {"address": A})])

    def test_connected_stops_trying_and_marks(self):
        p = policy((A, "Mine", True), (B, "Theirs", True))
        online(p, [A, B])
        p.on_event({"event": "status", "dongle": True, "phone": True, "name": "Mine"}, 1)
        self.assertEqual(p.tick(100), [])
        snap = p.snapshot()
        self.assertTrue(snap["phones"][0]["connected"])
        self.assertIsNone(snap["connecting"])

    def test_user_connect_overrides_autoconnect_off(self):
        p = policy((A, "Mine", True), (B, "Guest", False))
        online(p, [A, B])
        p.on_event({"event": "status", "phone": True, "name": "Mine"}, 1)
        self.assertEqual(p.on_action({"action": "connect", "address": B}, 2),
                         [("connect", {"address": B})])
        # The dongle drops A, then B comes up: kept, since the user asked for it.
        self.assertEqual(p.on_event({"event": "phone", "connected": False}, 3), [])
        out = p.on_event({"event": "status", "phone": True, "name": "Guest"}, 4)
        self.assertNotIn(("disconnect", {}), out)
        self.assertTrue(p.snapshot()["phones"][1]["connected"])

    def test_tapped_phone_never_comes_falls_back_to_list(self):
        p = policy((A, "Mine", True), (B, "Guest", True))
        online(p, [A, B])
        p.on_event({"event": "status", "phone": True, "name": "Mine"}, 1)
        p.on_action({"action": "connect", "address": B}, 2)
        p.on_event({"event": "phone", "connected": False}, 3)
        self.assertEqual(p.tick(3 + CONNECT_TIMEOUT), [("connect", {"address": A})])

    def test_unasked_autoconnect_off_phone_is_dropped(self):
        p = policy((A, "Guest", False))
        p.on_event({"event": "status", "dongle": True, "phone": False}, 0)
        out = p.on_event({"event": "status", "dongle": True, "phone": True, "name": "Guest"}, 1)
        self.assertEqual(out, [("disconnect", {})])

    def test_wired_phone_left_alone(self):
        p = policy((A, "Guest", False))
        out = p.on_event({"event": "status", "phone": True, "name": "Guest", "wifi": 0}, 1)
        self.assertEqual(out, [])

    def test_disconnect_searches_again(self):
        p = policy((A, "Mine", True))
        online(p, [A])
        p.on_event({"event": "status", "phone": True, "name": "Mine"}, 1)
        self.assertEqual(p.on_event({"event": "phone", "connected": False}, 2), [("inrange", {})])

    def test_already_online_at_start(self):
        p = policy((A, "Mine", True))
        self.assertEqual(p.on_event({"event": "status", "dongle": True, "phone": False}, 0),
                         [("inrange", {})])

    def test_paired_list_merges(self):
        p = policy((B, "Old name", False), (A, "Gone", True))
        p.on_event({"event": "paired", "phones": [{"address": C, "name": "New"},
                                                  {"address": B, "name": "Renamed"}]}, 0)
        self.assertEqual([(x.address, x.name, x.autoconnect) for x in p.phones],
                         [(B, "Renamed", False), (C, "New", True)])
        self.assertTrue(p.changed)

    def test_move_autoconnect_forget(self):
        p = policy((A, "1", True), (B, "2", True), (C, "3", True))
        p.on_action({"action": "move", "address": C, "to": 0}, 0)
        self.assertEqual([x.address for x in p.phones], [C, A, B])
        p.on_action({"action": "autoconnect", "address": A, "on": False}, 0)
        self.assertFalse(p.find(A).autoconnect)
        self.assertEqual(p.on_action({"action": "forget", "address": B}, 0),
                         [("forget", {"address": B})])
        self.assertEqual([x.address for x in p.phones], [C, A])


class Kind(unittest.TestCase):
    def test_kind_and_manual_disconnect_holds(self):
        p = policy((A, "Pixel", True))
        online(p, [A])
        p.on_event({"event": "status", "phone": True, "name": "Pixel"}, 1)
        self.assertEqual(p.snapshot()["kind"], "carplay")      # until the method arrives
        p.on_event({"event": "status", "phone": True, "name": "Pixel",
                    "method": "AndroidAuto"}, 1)
        self.assertEqual(p.snapshot()["kind"], "android-auto")
        self.assertEqual(p.snapshot()["phones"][0]["kind"], "android-auto")   # remembered
        self.assertTrue(p.changed)
        p.on_action({"action": "disconnect"}, 2)
        self.assertEqual(p.on_event({"event": "phone", "connected": False}, 3), [])
        self.assertEqual(p.snapshot()["kind"], "")
        self.assertEqual(p.on_action({"action": "search"}, 4), [("inrange", {})])


class Store(unittest.TestCase):
    def test_round_trip_and_bad_file(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "sub", "phones.json")
            s = PhoneStore(path)
            self.assertEqual(s.load(), [])
            s.save([Phone(A, "Mine", False)])
            self.assertEqual(s.load(), [Phone(A, "Mine", False)])
            with open(path, "w") as f:
                f.write("{nope")
            self.assertEqual(s.load(), [])


if __name__ == "__main__":
    unittest.main()
