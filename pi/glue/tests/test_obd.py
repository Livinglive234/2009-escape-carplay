import asyncio
import json
import os
import tempfile
import unittest

from glue import main
from glue.obd import MISSES_TO_SKIP, ObdCan, ObdPoller, note_miss


class Ask(unittest.IsolatedAsyncioTestCase):
    async def test_can_adapter_queues_and_answers(self):
        o = ObdCan("can0", lambda v: None, enabled=lambda: True)
        fut = o.ask(0x7E4, 0x7EC, b"\x22\x48\x01")
        self.assertEqual(o.jobs[0][:4], ("ask", 0x7E4, 0x7EC, b"\x22\x48\x01"))

        async def fake_request(sock, loop, fmt, payload, req_id, resp_id):
            return b"\x62\x48\x01\x10"
        o._request = fake_request
        await o._job(None, asyncio.get_running_loop(), "=IB3x8s", o.jobs.pop(0))
        self.assertEqual(await fut, b"\x62\x48\x01\x10")

    async def test_no_interface_answers_none(self):
        self.assertIsNone(await ObdCan(None, lambda v: None, enabled=lambda: True).ask(1, 2, b"\x22"))

    async def test_serial_adapter_answers_none(self):
        self.assertIsNone(await ObdPoller("/dev/x", lambda v: None, enabled=lambda: True).ask(1, 2, b"\x22"))


class Skipping(unittest.TestCase):
    def test_skipped_after_misses_but_never_speed(self):
        o = ObdCan("can0", lambda v: None, enabled=lambda: True)
        for _ in range(MISSES_TO_SKIP):
            note_miss(o, "coolant_f")
            note_miss(o, "speed_mph")
        self.assertIn("coolant_f", o.unsupported)
        self.assertNotIn("speed_mph", o.unsupported)


class Startup(unittest.IsolatedAsyncioTestCase):
    async def test_glue_starts_with_the_real_car_config(self):
        """Not the sim: the hybrid battery page reads the BECM through ObdCan.ask."""
        with tempfile.TemporaryDirectory() as d:
            cfg = dict(main.DEFAULTS)
            for k, v in cfg.items():
                if isinstance(v, str) and v.startswith(("/data/", "/run/")):
                    cfg[k] = os.path.join(d, os.path.basename(v))
            cfg["poweroff_command"] = None
            glue = main.Glue(cfg)
            self.assertIs(glue.hv.ask.__self__, glue.obd_can)


if __name__ == "__main__":
    unittest.main()
