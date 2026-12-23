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
                chunk = request or 64*MIB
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

    def test_large_read_and_verify_keep_one_submission_and_bounded_comparison(self):
        from disktest.file_provider import Pattern
        total = 17*MIB + 4096
        for mode in ("read", "verify"):
            with self.subTest(mode=mode), trial(unit=4096, blocks=total//4096,
                    window=total, request_bytes=64*MIB) as (order, image, root, *_):
                ui = prepare(order, mode)
                calls, recipes = [], []
                def record(f):
                    def io(fd, buffers, pos):
                        method = ui.session.active.action.method if ui.session and ui.session.active else None
                        if method in ("read", "pattern", "readback"):
                            self.assertEqual(len(buffers), 1)
                            calls.append((method, pos, len(buffers[0])))
                        return f(fd, buffers, pos)
                    return io
                def limit(fn):
                    def one(pattern, first, count):
                        recipes.append((fn.__name__, first, count))
                        self.assertLessEqual(count*pattern.logical, MIB)
                        return fn(pattern, first, count)
                    return one
                with patch.object(Pattern,"generate",limit(Pattern.generate)), \
                        patch.object(Pattern,"reference",limit(Pattern.reference)), \
                        patch.object(os,"pwritev",record(os.pwritev)), patch.object(os,"preadv",record(os.preadv)):
                    s = run(order, ui)
                self.assertEqual(s.decision().grade, "PASS")
                self.assertEqual(replay(root,s.journal_witness).history.review.decision,s.decision())
                methods = ["read"] if mode == "read" else ["pattern", "readback"]
                self.assertEqual(calls, [(method,0,total) for method in methods])
                if mode == "verify":
                    for recipe in ("generate", "reference"):
                        self.assertIn((recipe,17*MIB//4096,1),recipes)

    def test_damage_in_large_readback_retains_the_exact_bad_comparison_batch(self):
        from .test_direct_order import InterruptedVerification
        total = 4*MIB + 4096
        with trial(unit=4096, blocks=total//4096, window=total, request_bytes=total) as (order, _, root, *_):
            driver = InterruptedVerification()
            s = driver.reach(order,"readback")
            original = os.preadv
            def flip(fd, buffers, offset):
                done = original(fd,buffers,offset)
                if s.active.action.method == "readback":
                    buffers[0][2*MIB+13] ^= 1
                return done
            with patch("os.preadv",side_effect=flip):
                step(order,s)
            self.assertTrue(s.surface.coverage.covers("compared",0,2*MIB//4096))
            self.assertFalse(s.surface.coverage.covers("compared",2*MIB//4096,3*MIB//4096))
            self.assertIsNone(s.decision().grade)
            driver.advance(order,s)
            self.assertIn("comparison",s.decision().missing)
            self.assertEqual(replay(root,s.journal_witness).history.review.decision,s.decision())

    def test_station_zero_preference_is_scoped_and_bound_to_approval(self):
        from dataclasses import replace
        from .test_station_picker import bench
        from disktest.model import LayoutObservation, LayoutState, Order
        with bench(logical=4096) as (host,*_):
            row, station = host.select(host.refresh(), 1)
            target = row.drive.target
            layout = LayoutObservation(target, LayoutState.BLANK)
            order = Order(None,"HPE",True,long_step="write")
            p = plan(target, order, station.rules, layout=layout)
            self.assertIsNone(p.transfer)
            self.assertEqual(p.request_for("zero"), station.checkpoint)
            for method in ("read", "readback", "pattern", "compare"):
                self.assertEqual(p.request_for(method), 64*MIB)
            self.assertEqual(p.request_for("zero", retry=True), 64*MIB)
            with self.assertRaises(PermissionError):
                replace(p,zero_request_bytes=64*MIB).validate()
            source = json.loads(station.rules)
            for size in (None, 0, 512, True, "checkpoint", 64*MIB+1):
                source["profiles"]["hdd"]["zero_request_bytes"] = size
                with self.subTest(size=size), self.assertRaisesRegex(ValueError,"zero_request_bytes"):
                    plan(target,order,json.dumps(source),layout=layout)
            source["profiles"]["hdd"]["zero_request_bytes"] = 4*MIB
            small = plan(target,order,json.dumps(source),layout=layout)
            self.assertEqual(small.request_for("zero", retry=True), 4*MIB)
            self.assertNotEqual(small.scope_digest, p.scope_digest)

class CorrectionMemory(TestCase):
    def test_reuse_mapping_after_fence_and_compare_every_returned_block(self):
        import errno
        from disktest.simulation import direct_fixture
        for mode, mib in (("verify", 3), ("write", 17)):
            for damage in (False, True):
                rules = json.loads(direct_fixture.RULES)
                size = mib*MIB
                rules["retry_write_blocks"] = size//4096
                with self.subTest(mode=mode, damage=damage), patch.object(
                        direct_fixture, "RULES", json.dumps(rules)), trial(unit=4096,
                        blocks=size//4096, window=size, request_bytes=size) as (order, _, root, *_):
                    ui = prepare(order, mode)
                    s = order.start(ui, ui.preview)
                    for method in ("baseline", "write", "flush", "compare"):
                        self.assertEqual(step(order,s), method)
                    with patch("os.pwritev", side_effect=OSError(errno.EIO, "media")):
                        step(order,s)
                    if mode == 'write':
                        self.assertEqual(step(order, s), 'read')
                    wait = s.choose(s.clock)
                    if wait.method == 'wait':
                        s.clock = wait.wake
                    original, inspect = os.pwritev, os.preadv
                    buffers, reads = [], []
                    def submit(fd, data, offset):
                        buffers.extend(data)
                        return original(fd, data, offset)
                    def read(fd, data, offset):
                        n = inspect(fd, data, offset)
                        reads.append((offset, n, any(data[0] is b for b in buffers)))
                        if damage and offset+n == size:
                            data[0][-1] ^= 1
                        return n
                    with patch("os.pwritev", submit), patch("os.preadv", read):
                        step(order,s)
                    history = replay(root, s.journal_witness).history
                    self.assertEqual(bool(history.unresolved), damage)
                    self.assertEqual(sum(n for _, n, _ in reads), size)
                    self.assertTrue(all(reused for _, _, reused in reads))
                    if damage:
                        self.assertIsNone(s.decision().grade)
                        self.assertEqual(s.choose(s.clock).method,"reconcile")
                    else:
                        self.assertEqual(s.choose(s.clock).method,"flush")

class LocalisedReads(TestCase):
    def test_single_block_outage_owes_exactly_one_block_and_no_corrective_write(self):
        import errno
        unit, blocks = 4096, 257
        for mode, method, proof in (("read", "read", "read"), ("verify", "readback", "compared")):
            for bad in (0, 123, blocks-1):
                with self.subTest(mode=mode, bad=bad), trial(unit=unit, blocks=blocks,
                        window=blocks*unit, request_bytes=64*MIB) as (order, _, root, *_):
                    ui = prepare(order, mode)
                    s = order.start(ui, ui.preview)
                    original = os.preadv
                    attempts = []

                    def inject(fd, buffers, offset):
                        count = sum(map(len, buffers))//unit
                        if s.active.action.method == method and offset//unit <= bad < offset//unit + count:
                            attempts.append(count)
                            raise OSError(errno.EIO, "one unavailable logical block")
                        return original(fd, buffers, offset)

                    def advance(until):
                        for _ in range(80):
                            if until():
                                return
                            action = s.choose(s.clock)
                            if action.method == "wait":
                                self.assertIsNotNone(action.wake)
                                s.clock = action.wake
                            elif action.method == "review":
                                break
                            else:
                                step(order, s)

                    with patch.object(os, "preadv", inject):
                        advance(lambda: attempts and attempts[-1] == 1
                                and s.surface.coverage.count(proof) == blocks-1)
                    self.assertEqual(attempts[0], blocks)
                    self.assertEqual(attempts[-1], 1)
                    self.assertEqual(s.surface.coverage.gaps(proof), ((bad,bad+1),))
                    self.assertFalse(s.surface.incidents or s.failures)
                    self.assertIsNone(s.decision().grade)
                    advance(lambda: s.decision().complete)
                    self.assertEqual(s.decision().grade, "PASS")
                    self.assertTrue(s.decision().complete)
                    h = replay(root, s.journal_witness).history
                    self.assertEqual(h.review.decision, s.decision())
                    self.assertEqual(h.retry_bytes, 0)
                    self.assertEqual(h.principal_bytes, 0 if mode == "read" else blocks*unit)

class LocalisedWrites(TestCase):
    def test_diagnostic_read_cannot_expand_one_failed_request_into_a_full_pass(self):
        import errno
        unit, blocks, window = 4096, 32, 32768
        for bad in (None, 0, 3*window):
            with self.subTest(bad=bad), trial(unit=unit, blocks=blocks, window=window,
                    request_bytes=64*MIB) as (order, _, root, *_):
                ui = prepare(order)
                s = order.start(ui, ui.preview)
                real_read, real_write = os.preadv, os.pwritev
                errors, observed = [], []
                def fail(fd, data, offset):
                    if s.active.action.method == "zero" and offset == bad and not errors:
                        errors.append(offset)
                        raise OSError(errno.EIO, "zero interrupted")
                    return real_write(fd, data, offset)
                def inspect(fd, data, offset):
                    if s.active.action.method == "read":
                        observed.append((offset, sum(map(len,data))))
                    return real_read(fd, data, offset)
                with patch.object(os, "pwritev", fail), patch.object(os, "preadv", inspect):
                    self.finish(order, s)
                self.assertEqual(observed, [] if bad is None else [(bad,window)])
                self.assertEqual(s.surface.coverage.count("compared"),blocks if bad == 3*window else 0)
                self.assertTrue(s.decision().complete)
                self.assertEqual(replay(root,s.journal_witness).history.principal_bytes, blocks*unit)

    def finish(self, order, s):
        # Include a comparison sweep when the second fault follows prior writes.
        for _ in range(30 + (s.plan.target.blocks + s.transfer_blocks - 1)//s.transfer_blocks):
            a = s.choose(s.clock)
            if a.method in ("review", "reconcile"):
                return
            if a.method == "wait":
                s.clock = a.wake
            else:
                step(order,s)
        self.fail(s.choose(s.clock))

    def test_another_eio_on_the_second_correction_retires_only_that_request(self):
        import errno
        from io import BytesIO, StringIO
        from disktest.operator_io import export_prefix, verify_saved_report
        from disktest.controls import Command
        from disktest.execution import control
        from disktest.simulation import direct_fixture
        unit = 4096
        for fault in ("clean", "eio", "lost-fence"):
            rules = json.loads(direct_fixture.RULES)
            rules["profiles"]["hdd"]["zero_request_bytes"] = 4*unit
            rules["retry_write_blocks"] = 5
            with self.subTest(fault=fault), patch.object(direct_fixture, "RULES", json.dumps(rules)), \
                    trial(unit=unit, blocks=32, window=4*unit, request_bytes=unit) as (order, _, root, *_):
                ui = prepare(order)
                s = order.start(ui, ui.preview)
                write, sync = os.pwritev, os.fsync
                retries, tickets = [], []
                def submit(fd, data, offset):
                    if s.active.action.method == "zero":
                        if not s.active.retry and not offset:
                            raise OSError(errno.EIO, "initial interruption")
                        if s.active.retry:
                            retries.append(offset//unit)
                            tickets.append(s.active.action.span)
                            if fault != "clean" and len(retries) == 2:
                                raise OSError(errno.EIO, "retry interruption")
                    return write(fd, data, offset)
                def fence(fd):
                    if fault == "lost-fence" and fd == order.owner.disk_fd and len(retries) == 2:
                        raise OSError(errno.EIO, "fence unavailable")
                    return sync(fd)
                with patch.object(os, "pwritev", submit), patch.object(os, "fsync", fence):
                    self.finish(order, s)
                h = replay(root,s.journal_witness).history
                self.assertEqual(bool(h.unresolved), fault == "lost-fence")
                self.assertEqual(tickets, [(b,b+1) for b in retries])
                self.assertEqual(h.retry_bytes, len(retries)*unit)
                self.assertEqual(h.interrupted_bytes, 4*unit)
                self.assertEqual(h.initial_write_bytes, 28*unit)
                self.assertEqual(s.principal_blocks, 32)
                if fault == "lost-fence":
                    self.assertEqual(retries, [0,1])
                    self.assertEqual(s.choose(s.clock).method, "reconcile")
                    self.assertIsNone(s.decision().grade)
                    continue
                self.assertEqual(sorted(retries), [0,1,1,2,3] if fault == "eio" else [0,1,2,3])
                self.assertEqual(h.principal_bytes, 32*unit)
                self.assertEqual(h.interrupted_retry_bytes, unit if fault == "eio" else 0)
                self.assertEqual(s.surface.coverage.count("compared"),32 if fault == "eio" else 0)
                self.assertTrue(s.decision().complete)
                self.assertEqual(s.decision().grade,"PASS")
                self.assertTrue(control(s, Command.EXIT))
                out = StringIO()
                export_prefix(root, s.journal_witness, out, native=order.recorder)
                verify_saved_report(root, BytesIO(out.getvalue().encode()))
                self.assertEqual("Uncredited corrective write" in out.getvalue(), fault == "eio")

class ShortWholeRead(TestCase):
    def test_short_whole_read_must_make_fresh_smaller_calls_without_optimistic_credit(self):
        unit, total = 4096, 64
        with trial(unit=unit, blocks=total, window=unit*total,
                   request_bytes=unit*total) as (order, _, root, *_):
            ui = prepare(order, "read")
            s = order.start(ui, ui.preview)
            self.assertEqual(step(order,s), "baseline")
            read, attempts = os.preadv, []
            def short(fd, data, offset):
                n = read(fd, data, offset)
                if s.active.action.method == "read":
                    attempts.append((offset,n))
                    if n == unit*total:
                        return n-unit
                return n
            with patch.object(os, "preadv", short):
                self.assertEqual(step(order, s), "read")
                self.assertEqual(s.surface.coverage.count("read"),0)
                self.assertFalse(s.failures or s.surface.incidents)
                s.clock = 60
                self.assertEqual(step(order, s), "read")
            half = unit*total//2
            self.assertEqual(attempts, [(0,2*half),(0,half),(half,half)])
            self.assertFalse(s.gaps())
            h = replay(root,s.journal_witness).history
            self.assertEqual((h.principal_bytes, h.retry_bytes), (0,0))

class ReadOutage(TestCase):
    def test_deferred_siblings_share_the_same_clock_during_a_controller_outage(self):
        import errno
        from collections import Counter
        for mode, method, error in (("read", "read", errno.EIO), ("verify","readback",errno.EIO),
                                    ("read","read",errno.ETIMEDOUT), ("read","read",errno.EINVAL)):
            window = 2*MIB if error == errno.EIO else 32*4096
            with self.subTest(mode=mode,error=error), trial(unit=4096, blocks=512,
                    window=window, request_bytes=window) as (order, _, root, *_):
                ui = prepare(order, mode)
                s = order.start(ui, ui.preview)
                read, attempts = os.preadv, []
                def down(fd, data, offset):
                    if s.active.action.method == method:
                        attempts.append(s.clock)
                        raise OSError(error, "whole path outage")
                    return read(fd, data, offset)

                def pump(deadline):
                    for _ in range(65):
                        a = s.choose(s.clock)
                        if a.method == "review":
                            return
                        if a.method == "wait":
                            if a.wake > deadline:
                                return
                            s.clock = a.wake
                        else:
                            step(order,s)
                with patch.object(os, "preadv", down):
                    pump(125)
                self.assertIsNone(s.decision().grade)
                self.assertFalse(s.failures or s.surface.incidents)
                self.assertGreater(attempts[-1], 60)
                self.assertLessEqual(max(Counter(attempts).values()), 2)
                self.assertLessEqual(len(attempts), 10)
                recovered = []
                def up(fd, data, offset):
                    if s.active.action.method == method:
                        recovered.append(sum(map(len, data)))
                    return read(fd, data, offset)
                with patch.object(os, "preadv", up):
                    pump(1000)
                self.assertFalse(any(k[0] == method for k in s.backoff))
                self.assertLessEqual(len(recovered), 20)
                self.assertTrue(s.decision().complete)
                self.assertEqual(s.decision().grade,"PASS")
                self.assertEqual(replay(root,s.journal_witness).history.review.decision,s.decision())

class WidespreadDamage(TestCase):
    def test_skip_repeated_overlapping_transfers_on_a_bad_comparison(self):
        size = 8*MIB
        for fault in ("all", "first", "none"):
            with self.subTest(fault=fault), trial(unit=4096, blocks=size//4096,
                    request_bytes=size, window=size) as (order, _, root, *_):
                ui = prepare(order,"verify")
                s = order.start(ui,ui.preview)
                read, seen = os.preadv, []
                def stale(fd, data, offset):
                    n = read(fd, data, offset)
                    if s.active.action.method == "readback":
                        seen.append((offset, n))
                        if fault == "all" or (not offset and fault == "first"):
                            data[0][:] = bytes(n)
                    return n
                with patch.object(os, "preadv", stale):
                    for _ in range(32):
                        a = s.choose(s.clock)
                        if a.method in ("review","wait"):
                            break
                        step(order,s)
                self.assertEqual(seen[0], (0, size))
                if fault == "none":
                    self.assertEqual(len(seen),1)
                    self.assertEqual(s.decision().grade,"PASS")
                else:
                    self.assertIsNone(s.decision().grade)
                    self.assertIn("comparison",s.concerns)
                    self.assertEqual(seen[1], (MIB,MIB))
                    if fault == "all":
                        self.assertEqual(sum(n for _, n in seen), 2*size-MIB)
                        self.assertEqual(s.surface.coverage.count("compared"), 0)
                    else:
                        self.assertEqual([n//MIB for _, n in seen], [8,1,2,4])
                        self.assertEqual(s.surface.coverage.gaps("compared"), ((0,MIB//4096),))
                self.assertEqual(replay(root,s.journal_witness).history.review.decision,s.decision())
