import unittest

from glue import state
from glue.obd import FOREIGN_PAUSE, PIDS, ObdCan, parse, parse_frame, request_frame
from glue.vehicle import Vehicle

P = {p.name: p for p in PIDS}


class Obd(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(parse(P["rpm"], "41 0C 1A F8"), 1726.0)
        self.assertEqual(parse(P["rpm"], "410C1AF8\r"), 1726.0)
        self.assertEqual(parse(P["speed_mph"], "SEARCHING...\r410D32"), 31.07)     # 50 km/h
        self.assertEqual(parse(P["coolant_f"], "41055A"), 122.0)                  # 50 °C
        self.assertIsNone(parse(P["rpm"], "NO DATA"))
        self.assertIsNone(parse(P["rpm"], "410C1A"))           # short


class ObdCanFrames(unittest.TestCase):
    def test_request_and_reply(self):
        self.assertEqual(request_frame(P["rpm"])[:3], bytes([0x02, 0x01, 0x0C]))
        self.assertEqual(parse_frame(P["rpm"], bytes([4, 0x41, 0x0C, 0x1A, 0xF8, 0, 0, 0])), 1726.0)
        self.assertIsNone(parse_frame(P["rpm"], bytes([3, 0x41, 0x0D, 0x32, 0, 0, 0, 0])))
        self.assertIsNone(parse_frame(P["rpm"], bytes([3, 0x7F, 0x01, 0x12, 0, 0, 0, 0])))

    def test_another_tester_pauses_polling(self):
        o = ObdCan("can0", lambda v: None, lambda: True)
        o.seen(0x7E8, 10.0, ours=False)               # a reply: not a tester
        self.assertEqual(o.quiet_until, 0.0)
        o.seen(0x7DF, 10.0, ours=False)               # a scan tool's request
        self.assertEqual(o.quiet_until, 10.0 + FOREIGN_PAUSE)


class VehicleUpdates(unittest.TestCase):
    def test_doors_speed_events(self):
        v = Vehicle()
        ev = v.update({"doors": ["fl", "bogus"], "speed_mph": 12.04})
        self.assertEqual(ev, [state.CarDoors(frozenset({"fl"})), state.CarSpeed(12.0)])
        self.assertEqual(v.update({"doors": ["fl"], "speed_mph": 12.0}), [])
        v.update({"tpms": {"fl": {"psi": 32.5, "x": 1}, "zz": {"psi": 1}}, "locked": True,
                  "gauges": {"rpm": 900}})
        snap = v.snapshot()
        self.assertEqual(snap["tpms"], {"fl": {"psi": 32.5}})
        self.assertTrue(snap["locked"])
        self.assertEqual(snap["gauges"]["rpm"], 900)

    def test_lights(self):
        v = Vehicle()
        self.assertEqual(v.update({"lights": {"brake": True, "turn_l": True, "bogus": True, "low": 1}}), [])
        self.assertEqual(v.update({"lights": {"reverse": True}}), [state.CarReverse(True)])
        self.assertEqual(v.update({"lights": {"reverse": True}}), [])
        self.assertEqual(v.update({"lights": {"reverse": False}}), [state.CarReverse(False)])
        v.update({"lights": {"brake": False}})
        self.assertEqual(v.snapshot()["lights"], {"brake": False, "turn_l": True, "reverse": False})

    def test_launch_hold(self):
        v = Vehicle()
        v.update({"lights": {"brake": True}, "speed_mph": 0})
        self.assertEqual(v.update({"gauges": {"pedal_pct": 80}}), [state.LaunchHold(True)])
        self.assertEqual(v.update({"gauges": {"pedal_pct": 90}}), [])
        self.assertEqual(v.update({"lights": {"brake": False}}), [state.LaunchHold(False)])
        v.update({"speed_mph": 20, "lights": {"brake": True}})              # moving: no launch
        self.assertFalse(v.launch_hold)


class Logging(unittest.TestCase):
    def test_log_fields_handle_sets(self):
        from glue.main import _fields
        self.assertEqual(_fields(state.CarDoors(frozenset({"rr", "fl"}))), '{"open": ["fl", "rr"]}')


if __name__ == "__main__":
    unittest.main()
