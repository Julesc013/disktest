"""A01/A03/A04/A08/A17/A20/A28. Linux direct I/O on new private files only."""
import hashlib
from io import BytesIO, StringIO
import json
import os
from unittest import TestCase
from unittest.mock import patch

from .bench import ORDER
from .test_sas_capture import reply
from disktest.evidence import replay
from disktest.execution import control, run_session
from disktest.controls import Command
from disktest.model import Report
from disktest.operator_io import export_prefix, verify_saved_report
from disktest.simulation.direct_fixture import External, trial


def prepare(order, mode="write", brand=ORDER.brand, tail=False):
    ui = order.intake(long_step=mode, tail_sample=tail)
    for value in (ORDER.number,brand):
        ui.answer(value)
    if not ui.preview.transfer:
        ui.answer("none")
    return ui


def run(order, ui):
    run_session(lambda: order.start(ui,ui.preview), submit=order.submit, transfer=order.transfer,
                show=None, prompt=None, repaint=None, interactive=False,
                suspend=lambda s: s.lost or s.possible or s.concerns or s.sequence > 32)
    return ui.session


class DirectOrder(TestCase):
    def test_real_aligned_transfers_use_the_same_approval_and_receipts(self):
        for unit in (512,4096):
            for mode in ("write","read","verify","auto"):
                with self.subTest(unit=unit,mode=mode), trial(unit=unit) as row:
                    order, image, root, _, pages, issued, acquire = row
                    ui = prepare(order, mode, tail=True)
                    self.assertFalse(any(image.read_bytes()))
                    s = run(order,ui)
                    self.assertEqual(s.decision().grade,"PASS")
                    state = replay(root,s.journal_witness)
                    self.assertEqual(state.history.review.decision,s.decision())
                    self.assertEqual(state.history.sample_bytes, 2*unit)
                    self.assertEqual(state.history.principal_bytes,0 if mode=="read" else 128*unit)
                    self.assertEqual(state.history.review.method, "post")
                    self.assertEqual(issued.count("non-medium"),3)
                    data = image.read_bytes()
                    if mode == "read":
                        self.assertEqual(data,b"\xa5"*unit+bytes(126*unit)+b"\x5a"*unit)
                    elif mode == "verify":
                        seed = b"DiskTest/verify/v2\0"+bytes.fromhex(s.session_id)
                        seed += hashlib.sha256(s.plan.target.identity.encode()).digest()
                        seed += (1).to_bytes(8,"big")+unit.to_bytes(4,"big")
                        expected = b"".join(hashlib.shake_256(seed+i.to_bytes(8,"big")).digest(unit)
                                            for i in range(128))
                        stamp = b"DiskTest-v2\0" + bytes.fromhex(s.session_id) + (1).to_bytes(8,"big")
                        expected = expected[:510]+bytes(2)+expected[512:unit]+stamp+expected[unit+len(stamp):]
                        self.assertEqual(data,expected)
                        self.assertEqual(s.surface.coverage.count("compared"),128)
                    else:
                        self.assertEqual(data,bytes(128*unit))
                    self.assertTrue(control(s,Command.EXIT))
                    text = StringIO()
                    export_prefix(root,s.journal_witness,text,native=order.recorder)
                    verify_saved_report(root,BytesIO(text.getvalue().encode()))

    def test_denial_duplicate_claim_and_foreign_health_control(self):
        with trial() as (order, image, root, external, pages, issued, acquire):
            with self.assertRaises(BlockingIOError), acquire():
                self.fail("second order acquired")
            ui = prepare(order, brand="3PAR")
            self.assertTrue(ui.preview.transfer)
            self.assertFalse(any(image.read_bytes()))
        with trial() as (order, image, root, external, pages, issued, acquire):
            ui = prepare(order)
            s = order.start(ui,ui.preview)
            t = s.launch(s.choose(0),s.plan.target,0)
            with self.assertRaises(PermissionError):
                s.settle(t,Report(s.plan.target,"ok",ui.initial),0)
            order.submit(t,0)
            t = s.launch(s.choose(0),s.plan.target,0)
            with self.assertRaises(PermissionError):
                s.settle(t,Report(s.plan.target,"ok"),0)
            external.live = False
            with self.assertRaises(PermissionError), order.transfer(t,lambda:False):
                self.fail("lost custody after the synced intent")
            self.assertTrue(s.lost)
            self.assertFalse(any(image.read_bytes()))
            self.assertEqual(replay(root,s.journal_witness).history.sample_bytes,0)

    def test_substitution_and_changed_firmware_before_start(self):
        for error in ("name","firmware","approval"):
            with self.subTest(error=error), trial() as row:
                order, image, root, external, pages, issued, acquire = row
                ui = prepare(order)
                chosen = ui.preview
                if error == "name":
                    image.rename(image.parent/"old")
                    image.write_bytes(bytes(65536))
                elif error == "firmware":
                    pages["inquiry"] = reply("inquiry",pages["inquiry"].payload[:-1]+b"8")
                else:
                    ui.edit(long_step="verify")
                with self.assertRaises(PermissionError):
                    order.start(ui,chosen)
                self.assertFalse(any(image.read_bytes()))


def launch(s):
    return s.launch(s.choose(s.clock),s.plan.target,s.clock)


def step(order,s):
    t = launch(s)
    order.submit(t,s.clock)
    return t.action.method


class DirectFaults(TestCase):
    def test_multiple_previews_share_one_intake_and_one_final_verdict(self):
        with trial() as (order, image, root, external, pages, issued, acquire):
            ui = prepare(order, "write")
            ui.edit(long_step="read")
            ui.edit(long_step="verify")
            s = run(order, ui)
            self.assertTrue(control(s,Command.EXIT))
            report = StringIO()
            export_prefix(root,s.journal_witness,report,native=order.recorder)
            body = report.getvalue().encode()
            self.assertEqual(body.count(b"Result  PASS"),1)
            verify_saved_report(root,BytesIO(body))
            self.assertEqual(issued.count("non-medium"),3)

    def test_same_length_native_damage_cannot_be_ignored_until_export(self):
        with trial() as (order, image, root, external, pages, issued, acquire):
            ui = prepare(order)
            s = order.start(ui,ui.preview)
            self.assertEqual(step(order,s),"baseline")
            path = root/"sas.jsonl"
            raw = path.read_bytes()
            data = raw.replace(b"12000000ff00",b"12000000ff01",1)
            self.assertNotEqual(data,raw)
            path.write_bytes(data)
            with self.assertRaises((ValueError, OSError)):
                step(order,s)
            self.assertFalse(any(image.read_bytes()))
            self.assertIsNone(s.decision().grade)

    def test_a_short_write_is_not_retried_and_can_only_verify_as_incomplete(self):
        with trial() as (order, image, root, external, pages, issued, acquire):
            ui = prepare(order)
            s = order.start(ui,ui.preview)
            for name in ("baseline","write","flush","compare"):
                self.assertEqual(step(order,s),name)
            original = os.pwritev
            def short(fd, data, offset):
                return original(fd,[memoryview(data[0])[:512]],offset)
            with patch("os.pwritev",side_effect=short) as submit:
                self.assertEqual(step(order,s),"zero")
                self.assertEqual(submit.call_count,1)
            state = replay(root,s.journal_witness).history
            self.assertTrue(state.unresolved)
            self.assertEqual(s.choose(3600).method,"reconcile")
            self.assertIsNone(s.decision().grade)
            self.assertEqual(state.principal_bytes,0)
            report = StringIO()
            export_prefix(root,s.journal_witness,report,native=order.recorder)
            body = report.getvalue().encode()
            self.assertIn(b"Outstanding effect",body)
            self.assertIn(b"Result  No grade",body)
            with self.assertRaises(ValueError):
                verify_saved_report(root,BytesIO(body))
            verify_saved_report(root,BytesIO(body),incomplete=True)
            with self.assertRaises(ValueError):
                verify_saved_report(root,BytesIO(body.replace(b"No grade",b"PASS")),incomplete=True)

    def test_revoked_during_read_does_not_expect_a_fictional_final_page(self):
        with trial() as (order, image, root, external, pages, issued, acquire):
            ui = prepare(order, "read")
            s = order.start(ui,ui.preview)
            self.assertEqual(step(order,s),"baseline")
            t = launch(s)
            with order.transfer(t,lambda:False) as job:
                job.poll(0)
                external.live = False
                job.poll(0)
            self.assertTrue(s.lost)
            self.assertIsNone(s.decision().grade)
            report = StringIO()
            export_prefix(root,s.journal_witness,report,native=order.recorder)
            verify_saved_report(root,BytesIO(report.getvalue().encode()),incomplete=True)
            self.assertEqual(issued.count("non-medium"),2)

    def test_barrier_failure_and_uncertain_station_never_grant_credit(self):
        with trial() as (order, image, root, external, pages, issued, acquire):
            ui = prepare(order)
            s = order.start(ui,ui.preview)
            for name in ("baseline","write"):
                self.assertEqual(step(order,s),name)
            real_sync = os.fsync
            def fault(fd):
                if os.path.samestat(os.fstat(fd), image.stat()):
                    raise OSError("lost flush")
                real_sync(fd)
            with patch("os.fsync",side_effect=fault):
                self.assertEqual(step(order,s),"flush")
            self.assertIsNone(s.decision().grade)
            self.assertEqual(s.choose(1).method,"probe")
            self.assertEqual(step(order,s),"probe")
            self.assertEqual(s.surface.coverage.count("persisted"),0)


class Submission(TestCase):
    def test_native_response_reread_cannot_outlive_the_checked_mount_or_journal(self):
        from disktest.evidence import EVIDENCE_NAME
        for event in ("none", "mount", "journal", "zone"):
            with self.subTest(event=event), trial() as (order,image,root,*_):
                ui = prepare(order)
                s = order.start(ui, ui.preview)
                self.assertEqual(step(order,s), "baseline")
                t = launch(s)
                recorded = []
                read = os.pread
                journal = root/EVIDENCE_NAME
                def observe(fd, length, offset):
                    data = read(fd, length, offset)
                    if len(recorded) < 2 and os.path.samestat(os.fstat(fd),journal.stat()):
                        self.assertIn(b'"kind":"intent"', data)
                        recorded.append("intent")
                    elif len(recorded) == 2 and fd == order.recorder.fd:
                        recorded.append("native")
                        if event == "mount":
                            with (root.parent/"proc/101/task/101/mountinfo").open("a") as f:
                                f.write("67 31 8:0 / /changed rw - ext4 /dev/sda rw\n")
                        elif event == "zone":
                            (root.parent/"devices/sda/queue/zoned").unlink()
                        elif event == "journal":
                            journal.rename(root/"displaced")
                    return data
                with patch("os.pwritev",wraps=os.pwritev) as write:
                    try:
                        with order.transfer(t,lambda:False) as job, patch("os.pread",observe):
                            for _ in range(4):
                                if not job.settled:
                                    job.poll(s.clock)
                            self.assertTrue(job.settled)
                    except OSError:
                        if event != "journal":
                            raise
                        self.assertTrue(s.journal_failed)
                    self.assertEqual(recorded, ["intent", "intent", "native"])
                    self.assertEqual(write.call_count, int(event == "none"))
                self.assertEqual(any(image.read_bytes()), event == "none")
                self.assertIsNone(s.decision().grade)

    def test_changed_scope_during_last_intent_read_blocks_first_write(self):
        from disktest.evidence import EVIDENCE_NAME
        for event in ("none", "host-managed", "mount"):
            with self.subTest(event=event), trial(unit=4096) as (order,image,root,*_):
                ui = prepare(order, "verify")
                s = order.start(ui, ui.preview)
                self.assertEqual(step(order,s), "baseline")
                t = launch(s)
                intent_reads = []
                read = os.pread
                def observe(fd, length, offset):
                    data = read(fd, length, offset)
                    if os.path.samestat(os.fstat(fd), (root/EVIDENCE_NAME).stat()) and b'"kind":"intent"' in data:
                        intent_reads.append(offset)
                        if len(intent_reads) == 2:
                            if event == "mount":
                                with (root.parent/"proc/101/task/101/mountinfo").open("a") as f:
                                    f.write("67 31 8:0 / /changed rw - ext4 /dev/sda rw\n")
                            else:
                                (root.parent/"devices/sda/queue/zoned").write_text(event+"\n")
                    return data
                with order.transfer(t,lambda:False) as job, patch("os.pread",observe), \
                        patch("os.pwritev",wraps=os.pwritev) as write:
                    for _ in range(4):
                        if not job.settled:
                            job.poll(s.clock)
                    self.assertTrue(job.settled)
                    self.assertGreaterEqual(len(intent_reads), 2)
                    self.assertEqual(write.call_count, int(event == "none"))
                self.assertEqual(s.lost, event != "none")
                self.assertEqual(any(image.read_bytes()), event == "none")
                self.assertEqual(replay(root,s.journal_witness).history.sample_bytes, 4096 if event == "none" else 0)

    def test_recheck_between_the_two_layout_reads_before_start(self):
        for change in (False, True):
            with self.subTest(change=change), trial() as (order, image, root, *_):
                ui = prepare(order)
                original = os.preadv
                def first(fd, buffers, offset):
                    count = original(fd, buffers, offset)
                    if change and offset == 0:
                        (root.parent/"devices/sda/queue/zoned").write_text("host-aware\n")
                    return count
                with patch("os.preadv", side_effect=first) as read:
                    if change:
                        with self.assertRaises(PermissionError):
                            order.start(ui, ui.preview)
                    else:
                        order.start(ui, ui.preview)
                    self.assertEqual(read.call_count, 1 if change else 2)
                    self.assertFalse(any(image.read_bytes()))

    def test_read_and_barrier_recheck_custody_after_idle_observation(self):
        for method in ("read", "flush"):
            for event in ("none", "host-aware", "mount"):
                with self.subTest(method=method,event=event), trial() as (order,image,root,external,*_):
                    ui = prepare(order, "read")
                    s = order.start(ui, ui.preview)
                    for _ in range(10):
                        if s.choose(s.clock).method == method:
                            break
                        step(order, s)
                    t = launch(s)
                    self.assertEqual(t.action.method, method)
                    original = external.observe_activity
                    def change(*args):
                        result = original(*args)
                        if event == "mount":
                            with (root.parent/"proc/101/task/101/mountinfo").open("a") as f:
                                f.write("67 31 8:0 / /changed rw - ext4 /dev/sda rw\n")
                        else:
                            (root.parent/"devices/sda/queue/zoned").write_text(event+"\n")
                        return result
                    function = "preadv" if method == "read" else "fsync"
                    submit = getattr(os, function)
                    calls = []
                    def count(fd, *args):
                        if os.path.samestat(os.fstat(fd), image.stat()):
                            calls.append(fd)
                        return submit(fd, *args)
                    with order.transfer(t,lambda:False) as job, patch.object(os,function,count), \
                            patch.object(external,"observe_activity",change):
                        for _ in range(5):
                            if not job.settled:
                                job.poll(s.clock)
                        self.assertTrue(job.settled)
                    self.assertEqual(len(calls), int(event == "none"))
                    self.assertEqual(s.lost, event != "none")
                    self.assertIsNone(s.decision().grade)

    def test_zone_change_after_claim_blocks_first_and_later_submissions(self):
        # A06/A13/F06. Neither the approved row nor an earlier successful
        # request authorises a transfer against a changed queue.
        for after in (False, True):
            for model in ("none", "host-managed", "host-aware", None):
                with self.subTest(after=after, model=model), trial(blocks=4097,window=4097*512,request_bytes=1 << 20) as row:
                    order, image, root = row[:3]
                    ui = prepare(order)
                    s = order.start(ui,ui.preview)
                    self.assertEqual(step(order,s), "baseline")
                    if after:
                        for name in ("write","flush","compare"):
                            self.assertEqual(step(order,s), name)
                    t = launch(s)
                    path = root.parent/"devices"/"sda"/"queue"/"zoned"
                    with patch("os.pwritev",wraps=os.pwritev) as write, order.transfer(t,lambda:False) as job:
                        if after:
                            job.poll(0)
                            self.assertEqual(write.call_count, 1)
                        before = image.read_bytes()
                        if model is None:
                            path.unlink()
                        else:
                            path.write_text(model+"\n")
                        for _ in range(6):
                            if not job.settled:
                                job.poll(0)
                        self.assertTrue(job.settled)
                        if model == "none":
                            self.assertEqual(write.call_count, 3 if after else 1)
                            self.assertFalse(s.lost)
                        else:
                            self.assertEqual(write.call_count, int(after))
                            self.assertEqual(image.read_bytes(), before)
                            self.assertTrue(s.lost)
                            self.assertIsNone(s.decision().grade)
                            if not after:
                                self.assertEqual(replay(root,s.journal_witness).history.sample_bytes, 0)

    def test_first_and_later_submissions_recheck_mount_cancel_end_and_pause(self):
        from .test_linux_view import ROOT
        from disktest.controls import Actor
        for after in (False, True):
            for change in ("mount","cancel","end","pause","station"):
                with self.subTest(after=after, change=change), trial(blocks=4097,window=4097*512,request_bytes=1 << 20) as row:
                    order, image, root, external, pages, issued, acquire = row
                    ui = prepare(order)
                    s = order.start(ui,ui.preview)
                    self.assertEqual(step(order,s),"baseline")
                    if after:
                        for name in ("write","flush","compare"):
                            self.assertEqual(step(order,s),name)
                    t = launch(s)
                    cancel = False
                    with patch("os.pwritev",wraps=os.pwritev) as write, order.transfer(t,lambda:cancel) as job:
                        if after:
                            job.poll(0)
                            self.assertEqual(write.call_count,1)
                        if change == "mount":
                            (root.parent/"proc/101/task/101/mountinfo").write_text(
                                ROOT+"67 31 8:0 / /changed rw - ext4 /dev/sda rw\n")
                        elif change == "cancel":
                            cancel = True
                        elif change == "end":
                            self.assertTrue(control(s,Command.END))
                        elif change == "station":
                            external.live = False
                        else:
                            self.assertTrue(control(s,Command.INTERRUPT))
                        job.poll(0)
                        self.assertEqual(write.call_count,int(after))
                        if change == "pause":
                            self.assertEqual(s.actor,Actor.PAUSED)
                            self.assertTrue(control(s,Command.RESUME))
                            for _ in range(6):
                                if not job.settled:
                                    job.poll(0)
                            self.assertEqual(write.call_count,3 if after else 1)
                        self.assertTrue(job.settled)
                    if change != "pause":
                        self.assertEqual(s.lost,change in ("mount","station"))
                        state = replay(root,s.journal_witness).history
                        if not after:
                            self.assertEqual(state.sample_bytes,0)
                            self.assertFalse(state.unresolved)
                        self.assertIsNone(s.decision().grade)

    def test_reopen_preserves_the_current_station_and_rebinds_acquisition(self):
        from disktest.policy import plan
        from disktest.model import LayoutObservation, LayoutState
        with trial() as (order, image, root, external, pages, issued, acquire):
            ui = prepare(order)
            s = order.start(ui,ui.preview)
            self.assertEqual(step(order,s),"baseline")
            self.assertTrue(control(s,Command.END))
            for name in ("verify","post"):
                self.assertEqual(step(order,s),name)
            self.assertTrue(control(s,Command.REOPEN))
            rules = json.loads(s.plan.source)
            rules["profiles"]["hdd"]["write_limit_blocks"] = 300
            changed = plan(s.plan.target,s.plan.order,json.dumps(rules),
                           layout=LayoutObservation(s.plan.target,LayoutState.BLANK))
            with self.assertRaises(PermissionError):
                s.preview_reopen(changed)
            s.approve_reopen(s.preview_reopen())
            for _ in range(20):
                if s.choose(s.clock).method=="review" or s.lost:
                    break
                step(order,s)
            self.assertEqual(s.decision().grade,"PASS")
            self.assertEqual(issued.count("non-medium"),4)

    def test_persistent_read_outage_continues_the_unaffected_suffix(self):
        with trial() as (order, image, root, external, pages, issued, acquire):
            ui = prepare(order,"read")
            s = order.start(ui,ui.preview)
            step(order,s)
            original = os.preadv
            def read(fd, data, offset):
                if offset == 0:
                    raise OSError("host outage")
                return original(fd,data,offset)
            with patch("os.preadv",side_effect=read):
                self.assertEqual(step(order,s),"read")
                self.assertEqual(s.choose(0).span,(64,128))
                self.assertEqual(step(order,s),"read")
                self.assertEqual(s.surface.coverage.count("read"),64)
                self.assertFalse(s.surface.incidents)
                self.assertEqual(s.choose(0).method,"wait")
            s.clock = s.choose(0).wake
            self.assertEqual(step(order,s),"read")
            self.assertEqual(s.surface.coverage.count("read"),128)
            self.assertFalse(s.failures)
            self.assertFalse(any(image.read_bytes()))


class PathCorrelation(TestCase):
    def test_an_external_negative_is_denial_even_when_it_returns_normally(self):
        with trial() as (order, image, root, external, pages, issued, acquire):
            ui = prepare(order)
            external.check = lambda drive: False
            with self.assertRaises(PermissionError):
                order.start(ui,ui.preview)
            self.assertFalse(any(image.read_bytes()))

    def test_one_independently_confirmed_path_event_or_an_open_investigation(self):
        for condition in ("unknown","wrong","confirmed","increased"):
            with self.subTest(condition=condition), trial() as row:
                order, image, root, external, pages, issued, acquire = row
                ui = prepare(order,"read")
                s = order.start(ui,ui.preview)
                step(order,s)
                original = pages["non-medium"].payload
                pages["non-medium"] = reply("non-medium",original[:-1]+b"\x0b")
                for _ in range(14):
                    if s.choose(0).method=="path":
                        break
                    step(order,s)
                self.assertEqual(s.counter_change,(10,11))
                if condition != "unknown":
                    from disktest.sas_order import PathEvent
                    def observe(scope, ticket, drive, before, after):
                        return PathEvent(scope, ticket, "wrong" if condition=="wrong" else drive.target.identity,
                                         drive.target.instance, drive.namespace, 10, 11, "host-link-recovered",
                                         hashlib.sha256(b"separate fictional adapter event").hexdigest())
                    external.observe_path = observe
                if condition == "increased":
                    pages["non-medium"] = reply("non-medium",original[:-1]+b"\x0c")
                self.assertEqual(step(order,s),"path")
                self.assertIsNone(s.active)
                if condition == "confirmed":
                    self.assertFalse(s.unresolved_path)
                    self.assertEqual(step(order,s),"post")
                    self.assertEqual(s.decision().grade,"PASS")
                    self.assertTrue(control(s,Command.EXIT))
                    report = StringIO()
                    export_prefix(root,s.journal_witness,report,native=order.recorder)
                    verify_saved_report(root,BytesIO(report.getvalue().encode()))
                else:
                    self.assertTrue(s.unresolved_path)
                    self.assertIsNone(s.decision().grade)
                    if condition == "increased":
                        # The second movement needs a fresh closing reading.
                        self.assertEqual(step(order,s),"post")
                        self.assertIn("incomparable-path-evidence",s.concerns)
                        self.assertIn("post",s.proofs)
                        self.assertEqual(s.choose(0).method,"review")
                        self.assertIsNone(s.decision().grade)
                    else:
                        self.assertEqual(s.choose(0).method,"wait")
                    self.assertFalse(s.failures)


class ForegroundBoundary(TestCase):
    def test_foreground_can_advance_a_recipe_but_cannot_supply_bytes_or_flush_early(self):
        with trial() as (order,image,*_):
            ui = prepare(order)
            s = order.start(ui,ui.preview)
            self.assertEqual(step(order,s),"baseline")
            t = launch(s)
            self.assertEqual(t.action.method,"write")
            with order.transfer(t,lambda:False) as job:
                with self.assertRaises(AttributeError):
                    job.write(0,b"x"*512)
                for attr in ("storage","stream","barrier","read","owner","session"):
                    self.assertFalse(hasattr(job,attr))
                self.assertFalse(any(image.read_bytes()))
                while not job.settled:
                    job.poll(0)
                self.assertFalse(job.uncertain)
            self.assertEqual(image.read_bytes(),b"\xa5"*512+bytes(127*512))
            with self.assertRaises(PermissionError):
                with order.transfer(t,lambda:False):
                    self.fail("reissued settled ticket")


class RequestBoundaries(TestCase):
    """A12–A20. Real requests on temporary images, no device selection."""

    def test_small_requests_can_complete_the_layout_without_revoking_the_owner(self):
        for request in (4096, 16384, 17408, 32768):
            with self.subTest(request=request), trial(request_bytes=request) as (order, image, root, *_):
                ui = prepare(order, "read")
                original = os.preadv
                sizes = []
                def observe(fd, blocks, offset):
                    if ui.session and ui.session.active and ui.session.active.action.method == "verify":
                        sizes.append(sum(map(len, blocks)))
                    return original(fd, blocks, offset)
                with patch("os.preadv", side_effect=observe):
                    s = run(order, ui)
                self.assertFalse(s.lost)
                self.assertTrue(s.decision().complete)
                self.assertTrue(sizes)
                self.assertLessEqual(max(sizes), request)
                self.assertTrue(all(n % 512 == 0 for n in sizes))

    def test_host_outage_inside_a_checkpoint_preserves_prefix_and_visits_suffix(self):
        import errno
        with trial(request_bytes=4096) as (order, image, root, *_):
            ui = prepare(order, "read")
            s = order.start(ui, ui.preview)
            self.assertEqual(step(order,s), "baseline")
            original = os.preadv
            seen = []
            def read(fd, blocks, offset):
                seen.append(offset)
                if offset == 12288:
                    raise OSError(errno.EIO, "fictional host")
                return original(fd, blocks, offset)
            with patch("os.preadv", side_effect=read):
                self.assertEqual(step(order, s), "read")
                self.assertEqual(seen, [0,4096,8192,12288])
                self.assertEqual(s.surface.coverage.count("read"), 24)
                self.assertEqual(s.choose(0).span, (32,128))
                self.assertEqual(step(order, s), "read")
                self.assertEqual(step(order, s), "read")
                self.assertEqual(s.gaps(), ((24,32),))
                self.assertFalse(s.surface.incidents)
                self.assertFalse(s.failures)
                # The ordinary first-block sample is independent of this gap.
                self.assertEqual((s.choose(0).method, s.choose(0).span), ("write", (0,1)))
                state = replay(root, s.journal_witness)
                self.assertTrue(state.verified)
                stream = StringIO()
                export_prefix(root, s.journal_witness, stream, native=order.recorder)
                self.assertIn("Successful reads  61440 bytes", stream.getvalue())
            s.clock = 60
            self.assertEqual(s.choose(s.clock).span, (24,32))
            self.assertEqual(step(order, s), "read")
            self.assertFalse(s.gaps())
            self.assertFalse(any(image.read_bytes()))

    def test_late_cancellation_from_independent_transfer_port_cannot_write(self):
        with trial() as (order, image, root, *_):
            ui = prepare(order)
            s = order.start(ui, ui.preview)
            step(order, s)
            ticket = launch(s)
            self.assertEqual(ticket.action.method, "write")
            original = order.owner.check_dispatch
            cancelled = False
            def recheck():
                nonlocal cancelled
                original()
                cancelled = True
            with patch.object(order.owner, "check_dispatch", side_effect=recheck):
                with order.transfer(ticket, lambda: cancelled) as job:
                    while not job.settled:
                        job.poll(s.clock)
            self.assertTrue(cancelled)
            self.assertFalse(any(image.read_bytes()))
            self.assertFalse(replay(root, s.journal_witness).history.sample_bytes)


class InterruptedWrite(TestCase):
    """A16–20. A completed syscall may have changed only part of a failed request."""

    def prepare(self, order, mode):
        ui = prepare(order, mode)
        s = order.start(ui, ui.preview)
        for name in ("baseline", "write", "flush", "compare"):
            self.assertEqual(step(order, s), name)
        return s

    def test_partial_host_error_fences_and_rechecks_only_the_affected_request(self):
        import errno
        for mode in ("write", "verify"):
            with self.subTest(mode=mode), trial(request_bytes=4096) as (order, image, root, *_):
                s = self.prepare(order, mode)
                real_write, real_read = os.pwritev, os.preadv
                writes, reads = [], []
                def inject(fd, data, offset):
                    writes.append(offset)
                    if writes.count(12288) == 1 and offset == 12288:
                        real_write(fd, [memoryview(data[0])[:512]], offset)
                        raise OSError(errno.EIO, "simulated failed write")
                    return real_write(fd, data, offset)
                def observe(fd, data, offset):
                    if s.active and s.active.retry:
                        reads.append(offset)
                    return real_read(fd, data, offset)
                with patch("os.pwritev", side_effect=inject), patch("os.preadv", side_effect=observe):
                    step(order, s)
                    self.assertIsNone(s.possible)
                    self.assertIsNone(s.decision().grade)
                    self.assertEqual(s.surface.coverage.count("written"), 24)
                    self.assertEqual(s.surface.deferred, {24:32})
                    self.assertEqual(s.choose(0).span, (32,128))
                    early = replay(root, s.journal_witness)
                    self.assertEqual(early.history.principal_bytes, 12288)
                    self.assertEqual(early.history.interrupted_bytes, 4096)
                    self.assertEqual(s.principal_blocks, 32)
                    for _ in range(20):
                        if s.choose(s.clock).method == "review":
                            break
                        step(order, s)
                self.assertEqual(writes, list(range(0,65536,4096))+[12288])
                self.assertEqual(reads, [12288])
                self.assertTrue(s.decision().complete)
                self.assertEqual(s.decision().grade, "PASS")
                state = replay(root, s.journal_witness).history
                self.assertEqual(state.review.decision, s.decision())
                self.assertEqual((state.principal_bytes, state.retry_bytes), (65536, 4096))
                self.assertEqual(state.interrupted_bytes, 4096)
                self.assertTrue(control(s, Command.EXIT))
                out = StringIO()
                export_prefix(root, s.journal_witness, out, native=order.recorder)
                self.assertIn("Uncredited write  bytes [12288, 16384)", out.getvalue())
                verify_saved_report(root, BytesIO(out.getvalue().encode()))

    def test_correct_only_the_funded_prefix_of_two_failed_requests(self):
        """A16/A20. The unpaid suffix must stay open after a smaller repair."""
        import errno
        from disktest.simulation import direct_fixture
        for mode in ("write", "verify"):
            for available in (0, 9, 16):
                rules = json.loads(direct_fixture.RULES)
                rules["retry_write_blocks"] = available
                with self.subTest(mode=mode, blocks=available), patch.object(
                        direct_fixture, "RULES", json.dumps(rules)), trial(request_bytes=4096) as row:
                    order, image, root, *_ = row
                    s = self.prepare(order, mode)
                    write = os.pwritev
                    attempts, repairs = [], []
                    def submit(fd, buffers, offset):
                        length = sum(map(len, buffers))
                        if s.active.retry:
                            repairs.append((offset, length))
                        else:
                            attempts.append((offset, length))
                            if offset in (0, 4096):
                                raise OSError(errno.EIO, "two adjacent uncertain requests")
                        return write(fd, buffers, offset)
                    with patch.object(os, "pwritev", submit):
                        for _ in range(40):
                            action = s.choose(s.clock)
                            if action.method in ("review", "monitor"):
                                break
                            if action.method == "wait":
                                s.clock = action.wake
                            else:
                                step(order, s)
                    self.assertEqual(attempts, [(i,4096) for i in range(0,65536,4096)])
                    self.assertEqual(repairs, [(i,min(4096,available*512-i))
                                               for i in range(0,available*512,4096)])
                    self.assertEqual(s.surface.retry_budget, 0)
                    self.assertEqual(s.surface.coverage.count("written"),112+available)
                    if available == 16:
                        self.assertEqual(action.method,"review")
                        self.assertTrue(s.decision().complete)
                        self.assertEqual(s.decision().grade,"PASS")
                    else:
                        self.assertEqual(action.method,"monitor")
                        self.assertEqual(s.surface.coverage.count("persisted"),112+available)
                        self.assertEqual(s.gaps(), ((available,16),))
                        self.assertIsNone(s.decision().grade)
                        self.assertFalse(s.decision().complete)
                        self.assertTrue(control(s, Command.END))
                        for _ in range(8):
                            if s.choose(s.clock).method == "review":
                                break
                            step(order, s)
                    self.assertTrue(control(s, Command.EXIT))
                    history = replay(root, s.journal_witness).history
                    self.assertEqual(history.interrupted_bytes,8192)
                    self.assertEqual(history.retry_bytes,available*512)
                    out = StringIO()
                    export_prefix(root,s.journal_witness,out,native=order.recorder)
                    verify_saved_report(root,BytesIO(out.getvalue().encode()))

    def test_failed_write_with_unconfirmed_barrier_remains_unresolved(self):
        import errno
        with trial(request_bytes=4096) as (order, image, root, *_):
            s = self.prepare(order, "write")
            real = os.fsync
            def barrier(fd):
                if fd == order.owner.disk_fd:
                    raise OSError(errno.EIO, "cannot settle")
                return real(fd)
            with patch("os.pwritev", side_effect=OSError(errno.EIO, "write")) as submitted, \
                    patch("os.fsync", side_effect=barrier):
                step(order, s)
            self.assertEqual(submitted.call_count, 1)
            self.assertEqual(s.choose(86400).method, "reconcile")
            self.assertEqual(s.surface.coverage.count("written"), 0)
            self.assertTrue(replay(root, s.journal_witness).history.unresolved)
            self.assertIsNone(s.decision().grade)

    def test_first_fault_and_mismatching_corrective_read_never_establish_coverage(self):
        import errno
        with trial(request_bytes=4096) as (order, image, root, *_):
            s = self.prepare(order, "write")
            with patch("os.pwritev", side_effect=OSError(errno.EIO, "media or path")):
                step(order, s)
            self.assertEqual(s.surface.coverage.count("written"), 0)
            self.assertEqual(s.principal_blocks, 8)
            self.assertEqual(s.choose(0).span, (8,128))
            self.assertEqual(step(order, s), "zero")
            self.assertEqual(step(order, s), "zero")
            self.assertEqual(s.choose(0).span, (0,8))
            def corrupt(fd, buffers, offset):
                self.assertEqual(offset, 0)
                buffers[0][:] = b"!"*4096
                return 4096
            with patch("os.preadv", side_effect=corrupt):
                step(order, s)
            self.assertEqual(s.choose(86400).method, "reconcile")
            self.assertEqual(s.surface.coverage.count("written"), 120)
            state = replay(root, s.journal_witness).history
            self.assertTrue(state.unresolved)
            self.assertEqual(state.retry_bytes, 4096)
            self.assertIsNone(s.decision().grade)


class InterruptedVerification(TestCase):
    """A16–20. A checkpoint is neither an I/O request nor a retry allowance."""

    def reach(self, order, method):
        ui = prepare(order, "verify")
        s = order.start(ui, ui.preview)
        for _ in range(s.plan.target.blocks + 12):
            if s.choose(s.clock).method == method:
                return s
            step(order, s)
        self.fail("did not reach " + method)

    def advance(self, order, s, turns=24):
        for _ in range(turns):
            a = s.choose(s.clock)
            if a.method == "review":
                return
            if a.method == "wait":
                s.clock = a.wake
            else:
                step(order, s)

    def test_comparison_discrepancy_survives_later_io_failure_and_clean_retry(self):
        import errno
        for flip, failure in ((True,"eio"),(True,"short"),(True,None),
                              (False,"eio"),(False,"short"),(False,None)):
            with self.subTest(flip=flip, failure=failure), trial(
                    blocks=256,request_bytes=4096,window=65536) as (order, _, root, *_):
                s = self.reach(order,"readback")
                real, seen = os.preadv, []
                def inject(fd, data, offset):
                    n = real(fd, data, offset)
                    if s.active and s.active.action.method == "readback" and offset not in seen:
                        seen.append(offset)
                        if flip and offset == 8192:
                            data[0][17] ^= 255
                        if offset == 12288:
                            if failure == "eio":
                                raise OSError(errno.EIO, "one host error")
                            if failure == "short":
                                return n-512
                    return n
                with patch("os.preadv", side_effect=inject):
                    self.advance(order,s)
                self.assertIn(8192,seen)
                if flip:
                    self.assertNotEqual(s.decision().grade, "PASS")
                else:
                    self.assertEqual(s.decision().grade,"PASS")
                state = replay(root, s.journal_witness)
                self.assertTrue(state.verified)
                self.assertEqual(state.history.review.decision, s.decision())
                if flip:
                    self.assertTrue(control(s, Command.END))
                    self.advance(order,s)
                self.assertTrue(control(s, Command.EXIT))
                out = StringIO()
                export_prefix(root, s.journal_witness, out, native=order.recorder)
                if flip:
                    self.assertIn("Mismatch and digest range  [16, 24)",out.getvalue())
                if failure:
                    self.assertIn("Read interruption  [24, 32)",out.getvalue())
                if not flip:
                    self.assertIn("Successful readback  131072 bytes",out.getvalue())
                verify_saved_report(root,BytesIO(out.getvalue().encode()))

    def test_persistent_readback_failure_does_not_starve_other_blocks(self):
        import errno
        with trial(blocks=256,request_bytes=4096,window=65536) as (order, _, root, *_):
            s = self.reach(order, "readback")
            real = os.preadv
            def inject(fd, data, offset):
                if s.active and s.active.action.method == "readback" and offset == 12288:
                    raise OSError(errno.EIO, "one bad request")
                return real(fd, data, offset)
            with patch("os.preadv", side_effect=inject):
                self.advance(order, s, 24)
            # The first 8-block EIO retains its original record. Subsequent
            # checked reads establish the other seven blocks independently.
            self.assertEqual(s.surface.coverage.gaps("compared"), ((24,25),))
            self.assertEqual(s.surface.coverage.count("compared"),255)
            self.assertIsNone(s.decision().grade)
            self.assertFalse(s.failures)
            self.advance(order,s)
            self.assertEqual(s.decision().grade, "PASS")
            self.assertEqual(s.surface.coverage.count("compared"),256)
            self.assertTrue(control(s, Command.EXIT))
            out = StringIO()
            export_prefix(root, s.journal_witness, out, native=order.recorder)
            verify_saved_report(root, BytesIO(out.getvalue().encode()))

    def test_cancelled_suffix_resumes_as_principal_work(self):
        for window in (32768,65536):
            with self.subTest(window=window), trial(
                    blocks=256,request_bytes=4096,window=window) as (order, _, root, *_):
                s = self.reach(order,"pattern")
                ticket = launch(s)
                real, writes = os.pwritev, []
                def observe(fd, data, offset):
                    n = real(fd, data, offset)
                    writes.append(offset)
                    return n
                with patch("os.pwritev", side_effect=observe):
                    with order.transfer(ticket, lambda: bool(writes)) as job:
                        while not job.settled:
                            job.poll(s.clock)
                    self.assertEqual(writes,[0])
                    self.assertEqual(s.choose(s.clock).span[0],8)
                    self.advance(order,s)
                self.assertEqual(writes,list(range(0,131072,4096)))
                self.assertEqual(s.decision().grade, "PASS")
                state = replay(root, s.journal_witness).history
                self.assertEqual((state.principal_bytes,state.retry_bytes),(131072,0))

    def test_whole_request_mismatch_cannot_starve_suffix_or_other_retry(self):
        import errno
        for window in (4096,32768):
            with self.subTest(window=window), trial(
                    blocks=128,request_bytes=4096,window=window) as (order, _, root, *_):
                s = self.reach(order,"readback")
                real, reads = os.preadv, []
                def inject(fd, data, offset):
                    n = real(fd, data, offset)
                    if s.active and s.active.action.method == "readback":
                        reads.append(offset)
                        if offset == 8192:
                            data[0][17] ^= 255
                        if offset == 20480 and reads.count(offset) == 1:
                            raise OSError(errno.EIO,"temporary host failure")
                    return n
                with patch("os.preadv",side_effect=inject):
                    self.advance(order,s,40)
                self.assertEqual(s.surface.coverage.gaps("compared"),((16,24),))
                self.assertGreater(reads.count(8192),1)
                self.assertEqual(reads.count(20480),2)
                self.assertIn("comparison",s.decision().missing)
                self.assertNotIn("functional sample",s.decision().missing)
                self.assertIsNone(s.decision().grade)
                self.assertEqual(replay(root,s.journal_witness).history.review.decision,s.decision())

    def test_clean_recheck_keeps_the_discrepancy_without_reopening_a_good_sample(self):
        with trial(blocks=128,request_bytes=4096,window=32768) as (order, _, root, *_):
            s = self.reach(order,"readback")
            real = os.preadv
            def damage(fd,data,offset):
                n = real(fd,data,offset)
                if offset == 8192:
                    data[0][17] ^= 255
                return n
            with patch("os.preadv",side_effect=damage):
                step(order,s)
            self.advance(order,s)
            self.assertEqual(s.surface.coverage.count("compared"),128)
            self.assertEqual(s.decision().missing,("comparison",))
            self.assertIsNone(s.decision().grade)
            self.assertEqual(replay(root,s.journal_witness).history.review.decision,s.decision())


class ImageAlignment(TestCase):
    """A03/A08/A13/A30. Test the disposable backing before the synthetic drive exists."""

    def test_alignment_may_relocate_the_private_trial_without_changing_geometry(self):
        import errno
        from pathlib import Path
        from tempfile import TemporaryDirectory
        original = os.writev
        for unit in (512,1024,2048,4096):
            probes = []
            def host(fd, data):
                probes.append(len(data[0]))
                if len(probes) == 1:
                    raise OSError(errno.EINVAL,"host requires different alignment")
                return original(fd,data)
            with self.subTest(unit=unit), TemporaryDirectory() as folder, \
                    patch("tempfile.tempdir",folder), patch("os.writev",side_effect=host):
                with trial(unit=unit) as (order, image, root, *_):
                    self.assertEqual(probes,[unit,unit])
                    self.assertNotIn(Path(folder),image.parents)
                    self.assertEqual(order.drive.target.logical,unit)
                    self.assertFalse(any(image.read_bytes()))
                    self.assertTrue(run(order, prepare(order,"verify")).decision().complete)
                self.assertFalse(image.exists())
                self.assertEqual(list(Path(folder).iterdir()),[])

    def test_unrelated_host_failure_and_two_misaligned_stores_prevent_acquisition(self):
        import errno
        for error,count in ((errno.EIO,1),(errno.ENOSPC,1),(errno.EINVAL,2)):
            with self.subTest(error=error), patch("os.writev",side_effect=OSError(error,"failed")) as sent, \
                    patch("disktest.sas_order.acquire") as acquire:
                with self.assertRaises(OSError), trial():
                    self.fail("admitted without an aligned disposable host")
                self.assertEqual(sent.call_count,count)
                acquire.assert_not_called()
