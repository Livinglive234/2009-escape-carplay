import unittest

from glue import state
from glue.obd import PIDS, parse
from glue.vehicle import Vehicle

P = {p.name: p for p in PIDS}


class Obd(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(parse(P["rpm"], "41 0C 1A F8"), 1726.0)
        self.assertEqual(parse(P["rpm"], "410C1AF8\r"), 1726.0)
        self.assertEqual(parse(P["speed_kph"], "SEARCHING...\r410D32"), 50.0)
        self.assertEqual(parse(P["coolant_c"], "41055A"), 50.0)
        self.assertIsNone(parse(P["rpm"], "NO DATA"))
        self.assertIsNone(parse(P["rpm"], "410C1A"))           # short


class VehicleUpdates(unittest.TestCase):
    def test_doors_speed_events(self):
        v = Vehicle()
        ev = v.update({"doors": ["fl", "bogus"], "speed_kph": 12.04})
        self.assertEqual(ev, [state.CarDoors(frozenset({"fl"})), state.CarSpeed(12.0)])
        self.assertEqual(v.update({"doors": ["fl"], "speed_kph": 12.0}), [])
        v.update({"tpms": {"fl": {"psi": 32.5, "x": 1}, "zz": {"psi": 1}}, "locked": True,
                  "gauges": {"rpm": 900}})
        snap = v.snapshot()
        self.assertEqual(snap["tpms"], {"fl": {"psi": 32.5}})
        self.assertTrue(snap["locked"])
        self.assertEqual(snap["gauges"]["rpm"], 900)


if __name__ == "__main__":
    unittest.main()
