"""W14-01/05 · A13/A21. Capacity is neither a buffer nor a list of work."""
from dataclasses import replace
import json
from unittest import TestCase

from disktest.geometry import MAX_OFFSET
from disktest.model import LayoutObservation, LayoutState, Order
from disktest.policy import plan
from .test_station_picker import bench

GIB = 1 << 30
GOAL = 1 << 17


def select(host, disk, capacity):
    (disk/"size").write_text(str(capacity//512)+"\n")
    return host.select(host.refresh(),1)


def preview(row, station, mode):
    target = row.drive.target
    return plan(target, Order(None, target.brand, True, long_step=mode, tail_sample=True),
                station.rules, layout=LayoutObservation(target, LayoutState.BLANK))


class Capacity(TestCase):
    def test_medium_and_large_drives_trade_record_cost_against_time_to_finish_one_group(self):
        with bench(logical=4096) as (host,root,disk,*_):
            for capacity,expected in ((1<<40,1),((1<<40)+4096,2),(20*10**12,19),
                                      (96*10**12,32),(4<<50,32),((4<<50)+4096,33)):
                with self.subTest(capacity=capacity):
                    row, station = select(host,disk,capacity)
                    self.assertEqual(station.checkpoint,expected*GIB)
                    verify = preview(row,station,"verify")
                    self.assertEqual(verify.request_for("pattern"),64<<20)
                    self.assertEqual(verify.retry_write_blocks*4096,GIB)
                    self.assertEqual(verify.procedure.principal_bytes,2*capacity)

    def test_picker_scales_clean_evidence_while_calls_and_exposure_stay_bounded(self):
        for logical in (512,1024,2048,4096,8192,65536):
            with bench(logical=logical) as (host, root, disk, image, phy):
                for size in (24_000_000,37*10**9,96*10**12,GOAL*GIB,GOAL*GIB+logical,
                             24*10**15,64*(1<<50)+logical,96*10**15,MAX_OFFSET):
                    capacity = size - size%logical
                    with self.subTest(unit=logical,capacity=capacity):
                        row, station = select(host,disk,capacity)
                        count = (capacity+station.checkpoint-1)//station.checkpoint
                        self.assertEqual(station.checkpoint%GIB,0)
                        self.assertLessEqual(count,GOAL)
                        if station.checkpoint > 32*GIB:
                            self.assertLess((station.checkpoint-GIB)*GOAL,capacity)
                        else:
                            self.assertLess((station.checkpoint-GIB)*1024,capacity)
                            self.assertTrue(count<=1024 or station.checkpoint==32*GIB)
                        self.assertLess(station.evidence_bytes, 600<<20)
                        for mode in ("write","read","verify"):
                            p = preview(row,station,mode)
                            self.assertIsNone(p.transfer)
                            self.assertEqual(p.procedure.principal_bytes,capacity*(1+(mode=="verify")))
                            self.assertEqual(p.principal_write_limit,capacity)
                            self.assertEqual(p.retry_write_blocks*logical,GIB)
                            self.assertEqual(p.request_for("zero"),GIB)
                            self.assertEqual(p.request_for("pattern"),64<<20)
                            self.assertEqual(p.request_for("read"),64<<20)
                            self.assertEqual(p.procedure.samples[-1],(capacity//logical-1,capacity//logical))
                        self.assertFalse(any(image.read_bytes()))

    def test_one_more_block_than_an_exact_large_multiple_survives_policy_approval(self):
        with bench(logical=4096) as (host,root,disk,*_):
            row, station = select(host,disk,(64<<50)+4096)
            expected = 513*GIB
            self.assertEqual(station.checkpoint,expected)
            p = preview(row,station,"verify")
            self.assertEqual(json.loads(p.source)["profiles"]["hdd"]["checkpoint_bytes"],expected)
            other = json.loads(p.source)
            other["profiles"]["hdd"]["checkpoint_bytes"] += GIB
            revised = preview(row,replace(station,rules=json.dumps(other)),"verify")
            self.assertNotEqual(p.scope_digest,revised.scope_digest)
            with self.assertRaises(PermissionError):
                replace(p,source=json.dumps(other)).validate()
            with self.assertRaisesRegex(PermissionError,"checkpoint"):
                replace(station,checkpoint=GIB).check(row.drive)

    def test_invalid_size_definitions_and_unreviewed_large_requests_are_rejected(self):
        from unittest.mock import patch
        from disktest import workshop
        with bench(logical=4096) as (host,root,disk,*_):
            row, station = select(host,disk,64<<50)
            for key, value in (("base_bytes",0),("base_bytes",512),("base_bytes",GIB+4096),
                               ("windows_per_pass",True),("windows_per_pass",0),("typo",2)):
                raw = json.loads(workshop._TEMPLATE)
                raw["settlement"][key] = value
                with self.subTest(key=key,value=value), patch.object(workshop,"_TEMPLATE",json.dumps(raw)):
                    with self.assertRaisesRegex(ValueError,"settlement"):
                        workshop._rules(row.drive.target)
            for key in ("checkpoint_bytes","request_bytes","zero_request_bytes"):
                raw = json.loads(station.rules)
                settings = raw["profiles"]["hdd"]
                if key == "checkpoint_bytes":
                    del settings[key]
                else:
                    settings[key] = 2*GIB
                with self.subTest(key=key), self.assertRaisesRegex(PermissionError,"checkpoint"):
                    replace(station,rules=json.dumps(raw)).check(row.drive)

    def test_preferred_record_size_needs_complete_positive_aligned_data(self):
        from disktest import workshop
        with bench(logical=4096) as (host,root,disk,*_):
            row, _ = select(host,disk,20*10**12)
            base = dict(base_bytes=GIB, windows_per_pass=GOAL)
            target = row.drive.target
            self.assertEqual(workshop._checkpoint(target,base),GIB)
            for bad in (None,{},{"windows_per_pass":1},
                        {"windows_per_pass":False,"max_bytes":GIB},
                        {"windows_per_pass":1,"max_bytes":GIB+1},
                        {"windows_per_pass":0,"max_bytes":2*GIB}):
                with self.assertRaises(ValueError):
                    workshop._checkpoint(target,dict(base,preferred=bad))

    def test_unselected_verify_cannot_exclude_read_before_the_workload_choice(self):
        from disktest.evidence import reservation_bytes, check_storage
        from types import SimpleNamespace
        from unittest.mock import patch
        with bench(logical=4096) as (host,root,disk,*_):
            row, station = select(host,disk,24*10**15)
            def cost(mode):
                p = preview(row,station,mode)
                return reservation_bytes(p.procedure.evidence_records(
                    p.target.blocks,p.surface,station.checkpoint//p.target.logical))
            available = cost("read")
            self.assertLess(available, cost("verify"))
            space = SimpleNamespace(f_frsize=4096,f_bavail=(available+4095)//4096)
            with patch("os.fstatvfs",return_value=space):
                with self.assertRaises(PermissionError):
                    check_storage(host.records,cost("verify"),0)
                self.assertEqual(station.evidence_bytes,available)
                check_storage(host.records,station.evidence_bytes,0)

    def test_revised_verify_must_reserve_its_extra_records_before_publication(self):
        import errno
        from unittest.mock import patch
        from disktest import evidence, sas_order, workshop
        from .test_direct_order import prepare
        from .test_station_picker import private_station
        # Keep both the actual admission and the evidence extension real.
        # Smaller checkpoints make the projection diverge on a tiny file.
        template = json.loads(workshop._TEMPLATE)
        template["settlement"]["base_bytes"] = 4096
        for full in (False, True):
            with self.subTest(full=full), patch.object(workshop,"_TEMPLATE",json.dumps(template)), \
                    private_station(128,4096) as (host,root,image,opened):
                row, station = host.select(host.refresh(),1)
                with sas_order.acquire_native(row,root/"leases",host.records,station=station) as order:
                    ui = prepare(order,"read",tail=True)
                    before = ui.preview
                    self.assertEqual(ui.journal._limit,station.evidence_bytes)
                    if full:
                        with patch.object(evidence,"_allocate",side_effect=OSError(errno.ENOSPC,"full")):
                            with self.assertRaises(evidence.JournalUncertain):
                                ui.edit(long_step="verify")
                        self.assertIs(ui.preview,before)
                        with self.assertRaises((PermissionError, OSError)):
                            ui.start(before)
                    else:
                        revised = ui.edit(long_step="verify")
                        self.assertIsNot(before,revised)
                        self.assertGreater(ui.journal._limit,station.evidence_bytes)
                        with self.assertRaises(PermissionError):
                            ui.start(before)
                        ui.journal.check_preview(ui.journal.history.preview)
                    self.assertIsNone(ui.session)
                    self.assertFalse(any(image.read_bytes()))

    def test_symbolic_flush_partitions_once_and_keeps_unrelated_work(self):
        from .bench import Bench, HDD
        from disktest.model import Action
        class Span(tuple):
            comparisons = 0
            def __eq__(self, other):
                Span.comparisons += 1
                return super().__eq__(other)
        n = 2048
        job = Bench(replace(HDD,blocks=n+2))
        job.allow = True
        job.pending = [Span((i,i+1,0)) for i in range(n+2)]
        job.perform(Action("flush","interior range",(1,n+1)))
        self.assertEqual(job.pending, [(0,1,0),(n+1,n+2,0)])
        self.assertLessEqual(Span.comparisons, n)
        job.pending = [(0,2,0)]
        with self.assertRaisesRegex(AssertionError,"clips"):
            job.perform(Action("flush","partial",(1,2)))

    def test_short_measured_orders_and_unrepresentable_extents(self):
        from .measure_capacity import CASES, measure
        for size,unit,rate in CASES[:2]:
            for mode in ("write","read","verify"):
                result = measure(size,unit,rate,mode)
                self.assertEqual(result["result"],"PASS")
                self.assertEqual(result["principal_bytes"], size*(1+(mode=="verify")))
                self.assertEqual(sum(result["checkpoints"].values()),
                                 ((size+GIB-1)//GIB)*(1+(mode=="verify")))
        for invalid in (0,(64<<50)+1,MAX_OFFSET+1):
            with self.assertRaises(ValueError):
                measure(invalid,4096,rate,"verify")

    def test_last_aligned_offset_survives_a_single_window_preference(self):
        from unittest.mock import patch
        from disktest import workshop
        raw = json.loads(workshop._TEMPLATE)
        raw["settlement"]["windows_per_pass"] = 1
        for unit in (512,4096,65536):
            capacity = MAX_OFFSET - MAX_OFFSET%unit
            with self.subTest(unit=unit), patch.object(workshop,"_TEMPLATE",json.dumps(raw)), \
                    bench(logical=unit) as (host,root,disk,*_):
                row, station = select(host,disk,capacity)
                self.assertEqual(station.checkpoint,capacity)
                self.assertEqual(preview(row,station,"verify").procedure.principal_bytes,2*capacity)

    def test_known_journal_requirement_never_depends_on_optional_growth_headroom(self):
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from disktest import evidence
        import errno
        required = (511+3)*evidence._MAX_RECORD
        allocate = evidence._allocate
        for available in (required,required-1):
            with self.subTest(available=available), TemporaryDirectory() as home, \
                    evidence.new_journal(home,limit=16384,reserve=True,grow=True) as journal:
                def guarded(fd, size):
                    if size > available:
                        raise OSError(errno.ENOSPC,"full")
                    return allocate(fd,size)
                with patch.object(evidence,"_allocate",side_effect=guarded) as calls:
                    if available == required:
                        journal.check_capacity(511)
                        journal.require_reservation(home)
                    else:
                        with self.assertRaises(evidence.JournalUncertain):
                            journal.check_capacity(511)
                    calls.assert_called_once_with(journal._file_fd,required)

    def test_multiple_requests_per_window_repair_only_the_failed_request(self):
        from unittest.mock import patch
        from disktest import workshop
        from .measure_repair import MIB, UNIT, exercise
        rules = json.loads(workshop._TEMPLATE)
        rules["settlement"] = {"base_bytes":2*MIB,"windows_per_pass":2}
        rules["profiles"]["hdd"]["request_bytes"] = MIB//2
        length = 10*MIB+UNIT
        with patch.object(workshop,"_TEMPLATE",json.dumps(rules)):
            for offset in (None,0,2*MIB,6*MIB,10*MIB):
                with self.subTest(offset=offset):
                    result = exercise(length,offset)
                    self.assertEqual(result["window"],6*MIB)
                    self.assertEqual(result["principal"],
                                     [(i*MIB,2*MIB) for i in range(0,10,2)]+[(10*MIB,UNIT)])
                    expected = [] if offset is None else [(offset,UNIT)] if offset==10*MIB else [
                        (offset+i*MIB//2,MIB//2) for i in range(4)]
                    self.assertEqual(result["corrections"],expected)
                    self.assertEqual(result["comparison_bytes"],length if offset not in (None,0) else 0)
                    self.assertEqual(result["corrective_read_bytes"],sum(n for _,n in expected))
                    self.assertEqual(result["corrective_syncs"],len(expected))
                    self.assertEqual(result["independent_check_bytes"],length)
                    self.assertTrue(result["verified"])

    def test_corrective_trace_has_a_fixed_shape_even_for_equal_numeric_values(self):
        from .measure_repair import _corrective_reads
        request = [(0,4096)]
        write = ("write",0,4096)
        sync = ("sync",)
        read = ("read",0,4096)
        correct = [write,sync,read]
        self.assertEqual(_corrective_reads(request,correct),4096)
        for events in (correct+[None,read],[write,sync,("read",False,4096)],
                       [write,sync,("read",0,4096.0)],[write,sync,read+(0,)],
                       [("write",0,4096.0),sync,read],[write,sync,("read",)]):
            with self.subTest(events=events),self.assertRaisesRegex(AssertionError,"corrective proof"):
                _corrective_reads(request,events)

    def test_independent_file_check_cannot_mask_an_unverified_repair(self):
        from unittest.mock import patch
        from disktest import direct_io
        from .measure_repair import MIB, exercise
        # The bytes on the private file are correct either way. The observer
        # must still reject omission of the corrective fence or reread.
        for missing in ("read","sync"):
            with self.subTest(missing=missing):
                if missing=="read":
                    def no_read(worker, method, offset, buffers):
                        worker._fence()
                    replacement = patch.object(direct_io._Transfer,"_confirm",no_read)
                else:
                    fence = direct_io._Transfer._fence
                    def skip_retry_sync(worker):
                        if not worker.ticket.retry:
                            fence(worker)
                    replacement = patch.object(direct_io._Transfer,"_fence",skip_retry_sync)
                with replacement,self.assertRaisesRegex(AssertionError,"corrective proof"):
                    exercise(8*MIB,0)

    def test_blank_image_does_not_allocate_or_write_a_capacity_sized_buffer(self):
        from unittest.mock import patch
        from disktest.simulation import host_fixture
        from pathlib import Path
        size = 24*10**6
        original = Path.write_bytes
        def bounded(amount):
            if type(amount) is int and amount >= size:
                raise AssertionError("allocated a whole drive in memory")
            return bytes(amount)
        def write(path, data):
            self.assertLess(len(data),size)
            return original(path,data)
        with patch.object(host_fixture,"bytes",bounded,create=True), patch.object(Path,"write_bytes",write), \
                bench(logical=512,blocks=size//512) as (_,_,_,image,_):
            self.assertEqual(image.stat().st_size,size)
            with image.open("rb") as stream:
                for pos in (0,size//2,size-512):
                    stream.seek(pos)
                    self.assertEqual(stream.read(512),bytes(512))
                self.assertFalse(stream.read(1))

    def test_native_small_read_uses_one_call_and_two_endpoint_samples(self):
        from .measure_sparse import exercise
        result = exercise(24*10**6,512)
        self.assertEqual(result["requests"],1)
        self.assertEqual(result["last"],24*10**6)
        self.assertTrue(result["verified"])

    def test_human_units_distinguish_the_drive_from_a_two_leg_plan(self):
        from disktest.echo import Echo
        from disktest.records import Preview
        from .bench import GOOD
        for size,label,work in ((24*10**6,"24 MB","48 MB"),(48*10**9,"48 GB","96 GB"),
                                (36*10**12,"36 TB","72 TB"),(96*10**15,"96 PB","192 PB"),
                                ((64<<50)+4096,"~72.06 PB","~144.12 PB")):
            with self.subTest(size=size), bench(logical=512) as (host,_,disk,*_):
                row, station = select(host,disk,size)
                plan = preview(row,station,"verify")
                record = Preview.from_plan("0"*32,plan,GOOD)
                fields = {line.key.strip():line.text for line in Echo().rows(record)}
                self.assertIn(label+" ("+str(size)+" B)",row.describe())
                self.assertEqual(fields["Capacity"],label+" ("+str(size)+" bytes)")
                self.assertEqual(fields["Bytes to test"], fields["Capacity"])
                self.assertEqual(fields["Write and read back"], work+" ("+str(2*size)+" bytes)")

    def test_high_endpoint_is_checked_independently_and_logged_at_its_actual_offset(self):
        """Exercise native addressing and short review without a PB backing store."""
        import os
        from io import StringIO, BytesIO
        from unittest.mock import patch
        from disktest import sas_order
        from disktest.controls import Command
        from disktest.execution import control
        from disktest.report import export_prefix, verify_saved_report
        from .test_direct_order import prepare, step
        from .test_station_picker import private_station

        from .test_sat_order import disk
        from .test_workshop_drives import CASES, FIELD_MODELS

        def trial(size, unit, misplaced, *, ata=None):
            blocks = size//unit
            source = (disk(blocks=blocks,unit=unit,image_blocks=256,model=ata["model"],revision=ata["firmware"])
                      if ata else private_station(blocks,unit,image_blocks=256))
            with source as (host,root,image,*_):
                row, station = host.select(host.refresh(),1)
                self.assertEqual(row.drive.target.blocks,blocks)
                self.assertEqual(image.stat().st_size,256*unit)
                writes = []
                def translate(call, writing):
                    def submit(fd, buffers, start):
                        self.assertTrue(os.path.samestat(image.stat(),os.fstat(fd)))
                        length = sum(map(len,buffers))
                        if 0 <= start < start+length <= 128*unit:
                            local = start
                        elif size-128*unit <= start < start+length <= size:
                            local = 256*unit-(size-start)
                        else:
                            self.fail(("outside mapped endpoints",start,length))
                        if writing:
                            writes.append((start,length))
                            if misplaced and start==size-unit:
                                local -= unit
                        return call(fd,buffers,local)
                    return submit
                with patch.object(os,"preadv",translate(os.preadv,False)), \
                        patch.object(os,"pwritev",translate(os.pwritev,True)), \
                        sas_order.acquire_native(row,root/"leases",host.records,station=station) as order:
                    ui = prepare(order,"write",tail=True)
                    session = order.start(ui,ui.preview)
                    for expected in ("baseline","write","flush","compare","write","flush","compare"):
                        self.assertEqual(session.choose(session.clock).method,expected)
                        step(order,session)
                    self.assertEqual(writes,[(0,unit),(size-unit,unit)])
                    self.assertEqual(session.surface.coverage.count("written"),0)
                    self.assertEqual((blocks-1,blocks) in session.surface.confirmed_samples,not misplaced)
                    self.assertIsNone(session.decision().grade)
                    if misplaced:
                        self.assertEqual(session.journal.history.review.result,"mismatch")
                        return
                    self.assertTrue(control(session,Command.END))
                    for expected in ("verify","post"):
                        self.assertEqual(session.choose(session.clock).method,expected)
                        step(order,session)
                    self.assertEqual(session.choose(session.clock).method,"review")
                    self.assertFalse(session.decision().complete)
                    self.assertTrue(control(session,Command.EXIT))
                    output = StringIO()
                    export_prefix(host.records,session.journal_witness,output,native=order.recorder)
                    self.assertIn("bytes [%d, %d)" % (size-unit,size),output.getvalue())
                    verify_saved_report(host.records,BytesIO(output.getvalue().encode()))

        for size,unit in (((64<<50)+4096,4096),(96*10**15,512),((1<<63)-65536,65536)):
            for misplaced in (False,True):
                with self.subTest(size=size,unit=unit,misplaced=misplaced):
                    trial(size,unit,misplaced)

        # These are nominal field geometries and synthetic protocol replies.
        # No historical verdict or drive identifier supplies test authority.
        rows = [row for row in CASES+FIELD_MODELS if row["case"] in (4,5,6,121)]
        self.assertEqual([row["case"] for row in rows],[4,5,6,121])
        for row in rows:
            for misplaced in (False,True):
                with self.subTest(case=row["case"],misplaced=misplaced):
                    trial(row["size"],row["logical"],misplaced,ata=row)

    def test_long_delays_never_pass_on_busy_or_restart_a_completed_sweep(self):
        from .bench import Bench, HDD, ORDER
        from disktest.workshop import _rules
        drive = replace(HDD,blocks=24_000_000//512,logical=512,physical=512)
        rules,window = _rules(drive)
        for mode in ("read","write","verify"):
            with self.subTest(mode=mode):
                b = Bench(drive)
                b.layout = False
                b.admit(replace(ORDER,long_step=mode,tail_sample=True),policy=rules,
                        transfer_blocks=window//drive.logical)
                s = b.session
                method = s.plan.surface
                b.inject(method, *(["busy"]*130))
                b.inject("post", *(["busy"]*800))
                issued = checks = 0
                for _ in range(3000):  # Trial watchdog only.
                    op = b.step()
                    if op == method:
                        issued += 1
                        if issued <= 130:
                            self.assertEqual(s.surface.coverage.count(s.surface.proof),0)
                    if op == "post":
                        checks += 1
                        if checks == 1:
                            first = b.now
                        if checks <= 800:
                            self.assertIsNone(s.decision().grade)
                            self.assertFalse(s.decision().complete)
                    if op == "review":
                        break
                else:
                    self.fail(b.events[-8:])
                self.assertEqual((issued,checks),(131,801))
                self.assertEqual(len(b.spans("readback")),int(mode=="verify"))
                self.assertGreater(b.now-first,12*3600)
                self.assertEqual(b.calls[-1][0],"post")
                self.assertEqual(s.decision().grade,"PASS")
                self.assertTrue(s.decision().complete)
