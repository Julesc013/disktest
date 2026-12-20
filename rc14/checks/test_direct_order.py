"""A01/A03/A04/A08/A17/A20/A28. Linux direct I/O on new private files only."""
from contextlib import contextmanager
import ctypes
from dataclasses import replace
import hashlib
from io import BytesIO, StringIO
import json
import os
from unittest import TestCase
from unittest.mock import patch

from .bench import ORDER, RULES
from .test_discovery import rig
from .test_sas_capture import fixture, reply
from .. import sas_wire
from ..evidence import replay
from ..execution import control, run_session
from ..controls import Command
from ..model import Report
from ..operator_io import export_prefix, verify_saved_report


class External:
    """Separate synthetic exclusion supplied by a test station."""
    live = True

    def check(self, drive):
        if not self.live or drive.namespace != "lun-3":
            raise PermissionError("no station custody")


@contextmanager
def trial(*, unit=512, blocks=128, window=None):
    from .. import sas_order
    with rig(logical=unit, blocks=blocks) as (scan, picker, profile, root, node, image, peer):
        row = picker.select(scan(), 1)
        pages = fixture()
        pages["capacity"] = reply("capacity",(blocks-1).to_bytes(8,"big")+unit.to_bytes(4,"big")+bytes(20))
        commands = {v.command:k for k,v in pages.items()}
        issued = []
        def submit(fd, header):
            if not os.path.samestat(os.fstat(fd),image.stat()):
                raise AssertionError("wrong descriptor")
            key = commands[ctypes.string_at(header.cmdp,header.cmd_len)]
            issued.append(key)
            body = pages[key].payload
            ctypes.memmove(header.dxferp,body,len(body))
            header.resid = header.dxfer_len-len(body)
            return 0
        external = External()
        rules = json.loads(RULES)
        rules["revision"] = profile.policy
        rules["profiles"]["hdd"]["write_limit_blocks"] = 2
        route = sas_order.Station(profile,json.dumps(rules), window or unit*64, 2, external)
        def open_file(drive):
            if drive != row.drive:
                raise AssertionError("wrong drive")
            return os.open(image,os.O_RDWR | os.O_DIRECT | os.O_NOFOLLOW)
        def acquire():
            return sas_order.acquire(row,root/"leases",root/"records",sysfs=root,proc=root/"proc")
        with patch.object(sas_order,"_open_direct",side_effect=open_file) as opening, \
                patch.object(sas_wire,"_submit",side_effect=submit):
            with TestCase().assertRaises(PermissionError), acquire():
                raise AssertionError("test rules inherited device authority")
            opening.assert_not_called()
            with patch.object(sas_order,"STATIONS",(route,)):
                with acquire() as order:
                    yield order, image, root/"records", external, pages, issued, acquire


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
                        seed = b"DiskTest/verify/v1\0"+bytes.fromhex(s.session_id)
                        seed += hashlib.sha256(s.plan.target.identity.encode()).digest()
                        seed += (1).to_bytes(8,"big")+unit.to_bytes(4,"big")
                        expected = b"".join(hashlib.shake_256(seed+i.to_bytes(8,"big")).digest(unit)
                                            for i in range(128))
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
