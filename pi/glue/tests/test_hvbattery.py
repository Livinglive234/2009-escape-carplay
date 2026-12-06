import asyncio
import json
import os
import tempfile
import unittest

from glue.hvbattery import (FAKE_ENTRIES, Entry, FakeBecm, Health, History, HvBattery, decode,
                            load_entries, request)


class Decoding(unittest.TestCase):
    def test_request_and_decode(self):
        e = Entry("block_v", 0x7E4, 0x7EC, 0x4801, start=0, length=2, scale=0.001, count=3, stride=2)
        self.assertEqual(request(e), bytes([0x22, 0x48, 0x01]))
        reply = bytes([0x62, 0x48, 0x01]) + (13200).to_bytes(2, "big") + (13150).to_bytes(2, "big") \
            + (13210).to_bytes(2, "big")
        self.assertEqual(decode(e, reply), [13.2, 13.15, 13.21])
        self.assertIsNone(decode(e, bytes([0x7F, 0x22, 0x31])))
        self.assertIsNone(decode(e, reply[:5]))

    def test_signed_and_offset(self):
        e = Entry("current_a", 0x7E4, 0x7EC, 0x4803, start=2, length=2, scale=0.1, signed=True)
        reply = bytes([0x62, 0x48, 0x03, 0, 0]) + (-123).to_bytes(2, "big", signed=True)
        self.assertEqual(decode(e, reply), [-12.3])

    def test_load_entries(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "becm.json")
            with open(p, "w") as f:
                json.dump({"values": [{"name": "soc_pct", "req": "7E4", "resp": "7EC", "did": "4804",
                                       "scale": 0.5}, {"name": "bad"}]}, f)
            es = load_entries(p)
            self.assertEqual(len(es), 1)
            self.assertEqual((es[0].req, es[0].did, es[0].scale), (0x7E4, 0x4804, 0.5))
            self.assertEqual(load_entries(os.path.join(d, "none.json")), [])


class HealthNumbers(unittest.TestCase):
    def test_spread_and_resistance_find_the_weak_block(self):
        h = Health()
        for i in range(40):
            amps = (i % 10) * 10 - 40                     # -40 .. 50 A
            blocks = [13.2 - amps * (0.020 if b != 7 else 0.035) for b in range(10)]
            blocks[7] -= 0.05
            h.add({"current_a": amps, "block_v": blocks, "pack_v": sum(blocks)})
        s = h.snapshot()
        self.assertEqual(s["block_min"]["i"] if s["current_a"] >= 0 else 7, 7)
        r = s["resistance_mohm"]
        self.assertAlmostEqual(r[7], 35.0, places=1)
        self.assertAlmostEqual(r[0], 20.0, places=1)
        self.assertIn("delta_mv", s)
        self.assertIn("power_kw", s)


class Polling(unittest.TestCase):
    def test_fake_module_end_to_end(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = os.path.join(d, "hv.json")
            with open(cfg, "w") as f:
                json.dump({"current_a": 20, "weak_block": 3, "weak_mv": 80, "soc_pct": 60}, f)
            sent = []
            hv = HvBattery(FAKE_ENTRIES, FakeBecm(cfg).ask, lambda **f: sent.append(f), lambda: True,
                           History(os.path.join(d, "hist.jsonl")), "sim")
            asyncio.run(hv._round(0))
            hv.watch(True)
            v = sent[-1]["values"]
            self.assertEqual(len(v["block_v"]), 25)
            self.assertEqual(v["block_min"]["i"], 3)
            self.assertGreater(v["delta_mv"], 80)
            self.assertEqual(v["soc_pct"], 60)
            self.assertEqual(len(v["temp_f"]), 4)
            self.assertEqual(sent[-1]["missing"], [])
            self.assertIn("history", sent[-1])


if __name__ == "__main__":
    unittest.main()
