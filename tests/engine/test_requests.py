"""W14 A13. One continuous checkpoint split only for memory and control."""
import json
import os
from unittest import TestCase
from unittest.mock import patch

from .bench import HDD, ORDER, RULES
from disktest.simulation.direct_fixture import trial
from .test_direct_order import run, prepare
from disktest.policy import plan

MIB = 1024 * 1024


class Requests(TestCase):
    def test_default_and_tuned_requests_cover_exact_tail(self):
        unit = 4096
        total = 16*MIB+unit
        for request in (None, 2*MIB, 3*MIB):
            with self.subTest(request=request), trial(unit=unit, blocks=total//unit, window=total,
                                                      request_bytes=request) as (order, image, *_):
                writes = []
                original = os.pwritev
                def submit(fd, data, pos):
                    self.assertEqual(fd, order.owner.disk_fd)
                    writes.append((pos, len(data[0])))
                    return original(fd, data, pos)
                with patch("os.pwritev", side_effect=submit):
                    s = run(order, prepare(order))
                self.assertEqual(s.decision().grade, "PASS")
                chunk = request or 8*MIB
                self.assertEqual(writes, [(0, unit)] + [(pos, min(chunk, total-pos))
                                                       for pos in range(0, total, chunk)])
                self.assertEqual(image.stat().st_size, total)

    def test_invalid_buffer_is_caught_at_review(self):
        for raw in (0, -1, True, "4", 513, 17*MIB):
            with self.subTest(raw=raw), self.assertRaisesRegex(ValueError, "request_bytes"):
                settings = json.loads(RULES)
                settings["profiles"]["hdd"]["request_bytes"] = raw
                plan(HDD, ORDER, json.dumps(settings))
