"""W14 A13. One continuous checkpoint split only for memory and control."""
import json
import os
from unittest import TestCase
from unittest.mock import patch

from .bench import HDD, ORDER, RULES
from disktest.simulation.direct_fixture import trial
from .test_direct_order import run, prepare, step
from disktest.evidence import replay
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
                    writes.append((pos, sum(map(len, data))))
                    return original(fd, data, pos)
                with patch("os.pwritev", side_effect=submit):
                    s = run(order, prepare(order))
                self.assertEqual(s.decision().grade, "PASS")
                chunk = request or 8*MIB
                self.assertEqual(writes, [(0, unit)] + [(pos, min(chunk, total-pos))
                                                       for pos in range(0, total, chunk)])
                self.assertEqual(image.stat().st_size, total)

    def test_invalid_buffer_is_caught_at_review(self):
        for raw in (0, -1, True, "4", 513, (1 << 63)):
            with self.subTest(raw=raw), self.assertRaisesRegex(ValueError, "request_bytes"):
                settings = json.loads(RULES)
                settings["profiles"]["hdd"]["request_bytes"] = raw
                plan(HDD, ORDER, json.dumps(settings))

    def test_request_preference_does_not_expand_a_checkpoint_or_force_a_copy(self):
        total = 32*MIB + 4096
        for size in (17*MIB, 32*MIB, 64*MIB, 1024*MIB, 2048*MIB):
            with self.subTest(size=size), trial(unit=4096, blocks=total//4096,
                    window=total, request_bytes=size) as (order, image, root, *_):
                ui = prepare(order)
                original = os.pwritev
                spans = []
                def submit(fd, data, offset):
                    if ui.session.active.action.method == "zero":
                        self.assertEqual(fd, order.owner.disk_fd)
                        spans.append((offset, sum(map(len, data))))
                        # A large repeated value must not require a matching resident buffer.
                        unique = {id(item):len(item) for item in data}
                        self.assertLessEqual(sum(unique.values()), 16*MIB)
                    return original(fd, data, offset)
                with patch("os.pwritev", side_effect=submit), patch("subprocess.Popen", side_effect=AssertionError):
                    s = run(order, ui)
                self.assertEqual(spans, [(pos, min(size,total-pos)) for pos in range(0,total,size)])
                self.assertEqual(s.decision().grade, "PASS")
                self.assertEqual(replay(root,s.journal_witness).history.principal_bytes, total)
                with image.open("rb") as data:
                    for part in iter(lambda:data.read(MIB), b""):
                        self.assertEqual(part, bytes(len(part)))

    def test_short_vector_with_a_complete_first_part_does_not_credit_the_request(self):
        total = 32*MIB
        with trial(unit=4096, blocks=total//4096, window=total, request_bytes=total) as (order, _, root, *_):
            ui = prepare(order)
            s = order.start(ui,ui.preview)
            for name in ("baseline","write","flush","compare"):
                self.assertEqual(step(order,s), name)
            original = os.pwritev
            def short(fd, data, offset):
                self.assertGreater(len(data), 1)
                return original(fd, [data[0]], offset)
            with patch("os.pwritev",side_effect=short) as submit:
                self.assertEqual(step(order,s), "zero")
                self.assertEqual(submit.call_count, 1)
            history = replay(root,s.journal_witness).history
            self.assertTrue(history.unresolved)
            self.assertEqual(history.principal_bytes, 0)
            self.assertIsNone(s.decision().grade)
            self.assertEqual(s.choose(3600).method, "reconcile")
