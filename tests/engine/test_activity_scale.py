"""W14-05/06 · A21/A28. Preserve every elapsed command time without copying pages."""
from dataclasses import replace
from hashlib import sha256
import json
from tempfile import TemporaryDirectory
from unittest import TestCase

from disktest.diagnostics import recording
from disktest.preferences import Preferences
from disktest.sas_capture import encode_reply
from disktest.simulation.direct_fixture import reply
from .test_diagnostics import entries
from .test_linux_station import QUIET, history, page, port


def batch(ordinal, *, payload=None, ticket=3, idle=True, corrupt=False):
    def encode(name, data, shift):
        return encode_reply(replace(reply(name,data),duration_ms=(ordinal*shift)%7))
    replies = (encode("request-sense",QUIET,2),encode("ports",page(port()),3))
    digest = sha256(json.dumps(replies,separators=(",",":")).encode("ascii")).hexdigest()
    witness = dict(ordinal=ordinal,ticket=ticket,scope="private",idle=idle,
                   evidence="a"*64 if corrupt else digest)
    log = encode("diagnostics",history() if payload is None else payload,1)
    return witness,log,replies


def record(inputs):
    with TemporaryDirectory() as home:
        with recording(Preferences(debug_directory=home),"idle") as trace:
            for witness,log,wire in inputs:
                trace.activity(witness,log,station=wire)
        return entries(trace.path)


class ClosingReplies(TestCase):
    """Every closing query still has its own response and its own timing."""

    def capture(self, corroborated=False, metered=False, change=None, count=64, revise=False,
                operator=False):
        from contextlib import ExitStack
        from pathlib import Path
        from disktest.sas_capture import station_digest
        from disktest.simulation.host_fixture import PAGES
        from .test_operator_files import access
        from .test_sas_phy import current, log
        from .test_sas_writes import statistics
        link = [("diagnostics",history()),("request-sense",QUIET),("ports",log())]
        if corroborated:
            link.extend((("phy-control",current()),("ports",log())))
        identity = list(zip(("inquiry","serial","identity","characteristics","capacity"),PAGES))

        def group(pages, start):
            return tuple(encode_reply(replace(reply(name,data),duration_ms=(start+i)%13))
                         for i,(name,data) in enumerate(pages))

        activity, closing = [], []
        session = "1"*32
        with TemporaryDirectory() as home:
            with ExitStack() as stack:
                if operator:
                    _,trace,_ = stack.enter_context(access(Path(home)))
                else:
                    trace = stack.enter_context(recording(Preferences(debug_directory=home),"dispatch"))
                for n in range(1, count+1):
                    head, *wire = group(link+identity, n)
                    revision = 2 if revise and n >= 2 else 1
                    scope = "%s:%d:%s" % (session,revision,str(revision)*64)
                    witness = dict(ordinal=n, ticket=5, scope=scope, idle=True,
                                   evidence=station_digest(wire))
                    trace.activity(witness, head, station=tuple(wire))
                    activity.append((witness,head,wire))
                    replies = list(group(link, n+7))
                    if metered:
                        replies.append(encode_reply(reply("statistics",statistics(700+n))))
                    packet = dict(schema=3,phase="recheck",session=session,ticket=5,
                                  method="pattern",replies=replies)
                    if n == 2 and change:
                        change(trace,packet)
                    trace.event("sas",batch=packet)
                    closing.append(packet)
            if operator:
                path, = Path(home,"debug").iterdir()
            else:
                path = trace.path
            rows = entries(path)
        return rows, json.loads(json.dumps(activity)), json.loads(json.dumps(closing))

    def test_interleaved_write_checks_retain_each_reply_without_recopied_pages(self):
        from disktest import diagnostics
        for physical in (False, True):
            for metered in (False, True):
                with self.subTest(physical=physical, metered=metered):
                    rows, activity, closing = self.capture(physical, metered)
                    size = lambda values: len(json.dumps(values,separators=(",",":")))
                    # Include event metadata and the header in the compact
                    # cost, but charge only the payloads to the reference.
                    self.assertLess(size(rows)*4, size([activity,closing]))
                    self.assertEqual(list(diagnostics.expand_activity(rows)), activity)
                    self.assertEqual(list(diagnostics.expand_sas(rows)), closing)
                    self.assertEqual(sum(r["event"]=="sas-confirm" for r in rows),64)

    def test_separate_operator_writer_reconstructs_multiple_batches_and_real_durations(self):
        from disktest import diagnostics
        count = diagnostics.ACTIVITY_BATCH+2
        rows, before, after = self.capture(True, True, operator=True, count=count)
        self.assertEqual([r["seq"] for r in rows], list(range(1,len(rows)+1)))
        self.assertEqual(sum(r["event"]=="sas-confirm" for r in rows), count)
        self.assertEqual(rows[-1]["event"], "close")
        self.assertEqual(rows[-1]["dropped"], 0)
        self.assertEqual(list(diagnostics.expand_activity(rows)), before)
        self.assertEqual(list(diagnostics.expand_sas(rows)), after)

    def test_unrelated_missing_or_changed_reply_is_kept_in_full(self):
        from disktest import diagnostics
        for change in (lambda t,b: b.update(ticket=3), lambda t,b: b.update(session="other"),
                       lambda t,b: b.update(phase="lost"), lambda t,b: t.event("control",action="end"),
                       lambda t,b: b["replies"].pop(),
                       lambda t,b: b["replies"].__setitem__(1,encode_reply(reply("request-sense",b"busy")))):
            with self.subTest(change=change):
                rows, activity, closing = self.capture(change=change,count=3)
                self.assertEqual([r["batch"] for r in rows if r["event"]=="sas"],[closing[1]])
                self.assertEqual(list(diagnostics.expand_activity(rows)),activity)
                self.assertEqual(list(diagnostics.expand_sas(rows)),closing)

    def test_new_approval_starts_a_new_reference_even_on_the_same_ticket_number(self):
        from disktest import diagnostics
        rows, activity, closing = self.capture(count=3, revise=True)
        sources = [r["seq"] for r in rows if r["event"]=="activity"]
        self.assertEqual(len(sources), 2)
        self.assertEqual([r["source"] for r in rows if r["event"]=="sas-confirm"],
                         [sources[0], sources[1], sources[1]])
        self.assertEqual(list(diagnostics.expand_activity(rows)),activity)
        self.assertEqual(list(diagnostics.expand_sas(rows)),closing)

    def test_references_cannot_borrow_an_ordinal_source_or_another_schema(self):
        from disktest import diagnostics
        rows, _, _ = self.capture(count=2)
        self.assertEqual(rows[2]["event"], "sas-confirm")
        i = 2
        ref = rows[i]
        for altered in (dict(ref,source=True),dict(ref,source=ref["source"]+1),
                        dict(ref,ordinal=2),dict(ref,ordinal=True),
                        dict(ref,durations_ms=[1,2]),dict(ref,durations_ms=[1,-1,2]),
                        dict(ref,batch=dict(ref["batch"],ticket=6))):
            with self.subTest(altered=altered), self.assertRaises(ValueError):
                list(diagnostics.expand_sas(rows[:i]+[altered]))
        for modified in ([dict(rows[0],schema=4)]+rows[1:], rows[:i]+[ref,ref],
                         rows[:i]+[{"event":"problem"},ref], rows[:1]+[ref]):
            with self.assertRaises(ValueError):
                list(diagnostics.expand_activity(modified))


class IdleDurations(TestCase):
    def test_dense_timing_archives_have_a_distinct_schema_and_old_interruptions_still_seal(self):
        from disktest import diagnostics
        from io import BytesIO
        rows = record([batch(i) for i in range(1,12)])
        self.assertEqual(rows[0]["schema"],5)
        old_rows = [dict(rows[0],schema=2)]+rows[1:]
        self.assertEqual(list(diagnostics.expand_activity(old_rows)),list(diagnostics.expand_activity(rows)))
        self.assertTrue(any("durations_ms" in row for row in rows))
        for invalid in (1,6,True,2.0):
            with self.assertRaises(ValueError):
                list(diagnostics.expand_activity([dict(rows[0],schema=invalid)]+rows[1:]))
        identity = rows[0]["id"]
        header = diagnostics._line(dict(rows[0],schema=1))
        old = b"".join(diagnostics._blocks(BytesIO(header),identity))
        self.assertTrue(old.startswith(header))
        self.assertEqual(json.loads(old.splitlines()[1])["data"]["event"],"interrupted")
        for bad in (True,6,1.0):
            with self.assertRaises(ValueError):
                list(diagnostics._blocks(BytesIO(diagnostics._line(dict(rows[0],schema=bad))),identity))

    def test_dense_durations_are_stored_in_command_order_without_per_call_ordinals(self):
        from disktest.diagnostics import expand_activity
        first = 596000
        inputs = [batch(n) for n in range(first,first+255)]
        rows = record(inputs)
        self.assertEqual(list(expand_activity(rows)),json.loads(json.dumps(inputs)))
        index, = [i for i,row in enumerate(rows) if row["event"]=="activity-repeat"]
        entry = rows[index]
        values = [n*m%7 for n in range(first+1,first+255) for m in (1,2,3)]
        self.assertEqual(entry.get("durations_ms"),values)
        self.assertNotIn("timings_ms",entry)
        for damaged in (dict(durations_ms=values[:-1]),dict(durations_ms=values+[1]),
                        dict(durations_ms=values[:-1]+[True]),dict(durations_ms=None),
                        dict(durations_ms=values[:-1]+[-1]),dict(timings_ms=[])):
            with self.assertRaises(ValueError):
                list(expand_activity(rows[:index]+[dict(entry,**damaged)]))

    def test_one_timing_change_in_an_idle_group_keeps_only_the_difference(self):
        from disktest.diagnostics import expand_activity
        inputs = [batch(n*7+int(n==30)) for n in range(1,101)]
        for n,(witness,_,_) in enumerate(inputs,1):
            witness["ordinal"] = n
        rows = record(inputs)
        self.assertEqual(list(expand_activity(rows)),json.loads(json.dumps(inputs)))
        group, = [r for r in rows if r["event"]=="activity-repeat"]
        self.assertEqual(group["timings_ms"],[[30,1,2,3]])
        self.assertNotIn("durations_ms",group)

    def test_time_only_changes_do_not_duplicate_three_native_pages(self):
        inputs = [batch(n) for n in range(1,513)]
        rows = record(inputs)
        self.assertLess(sum(e["event"]=="activity" for e in rows),10)
        self.assertLess(len(json.dumps(rows)),len(json.dumps(inputs))//8)
        from disktest.diagnostics import expand_activity
        self.assertEqual(list(expand_activity(rows)),json.loads(json.dumps(inputs)))

    def test_never_fold_content_or_ordinal_changes_busy_or_invalid_witnesses(self):
        inputs = [batch(1),batch(2,payload=b"changed"),batch(3,ticket=7),
                  batch(5),batch(6,corrupt=True),batch(7,idle=False),batch(8)]
        rows = record(inputs)
        self.assertEqual(len([e for e in rows if e["event"]=="activity"]),len(inputs))

    def test_inconsistent_encoded_activity_never_gains_a_new_interpretation(self):
        from disktest.diagnostics import expand_activity
        rows = record([batch(1),batch(2),batch(3)])
        index = next(i for i,r in enumerate(rows) if r["event"]=="activity-repeat")
        for bad in (dict(additional=5),dict(source=-1),dict(timings_ms=[[3,0,0,0],[2,1,1,1]]),
                    dict(timings_ms=[[2,0,-1,0]]),dict(timings_ms=[[2,False,0,1]]),
                    dict(timings_ms=[[2,1]]),dict(timings_ms=[None]),dict(timings_ms=[[]])):
            changed = list(rows)
            changed[index] = dict(changed[index],**bad)
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                list(expand_activity(changed))

    def test_one_large_window_keeps_one_reference_across_sync_and_batch_boundaries(self):
        from unittest.mock import patch
        from disktest import diagnostics
        clock = [0]
        with TemporaryDirectory() as home, patch.object(diagnostics.time,"monotonic",lambda:clock[0]):
            with recording(Preferences(debug_directory=home),"idle") as trace:
                for n in range(1,10929):
                    # 683 GiB in 64 MiB calls. The clock first crosses a sync
                    # every 90 calls, then a batch before every sync.
                    clock[0] += (64<<20)/(200_000_000 if n<513 else 8_000_000_000)
                    witness,log,wire = batch(n)
                    trace.activity(witness,log,station=wire)
                    self.assertLessEqual(trace.repeated,diagnostics.ACTIVITY_BATCH)
                    self.assertLess(clock[0]-trace.last_sync,diagnostics.SYNC_SECONDS)
            rows = entries(trace.path)
        anchors = [e for e in rows if e["event"]=="activity"]
        self.assertEqual(len(anchors),1)
        groups = [e for e in rows if e["event"]=="activity-repeat"]
        self.assertGreater(len(groups),40)
        self.assertEqual({e["source"] for e in groups},{anchors[0]["seq"]})
        for i,restored in enumerate(diagnostics.expand_activity(rows),1):
            self.assertEqual(restored,json.loads(json.dumps(batch(i))))
        self.assertEqual(i,10928)

    def test_continuation_cannot_jump_repeat_a_range_or_cross_an_event(self):
        from unittest.mock import patch
        from disktest import diagnostics
        inputs = [batch(n) for n in range(1,8)]
        with patch.object(diagnostics,"ACTIVITY_BATCH",2):
            rows = record(inputs)
        self.assertEqual(list(diagnostics.expand_activity(rows)),json.loads(json.dumps(inputs)))
        groups = [i for i,e in enumerate(rows) if e["event"]=="activity-repeat"]
        self.assertEqual(len(groups),3)
        a,b,c = groups
        for changed in (rows[:a]+rows[b:], rows[:b]+[rows[a]]+rows[b:],
                        rows[:b]+[{"event":"snapshot"}]+rows[b:],rows[:b]+rows[c:],
                        rows[:b]+[dict(rows[b],source=float(rows[b]["source"]))]+rows[c:],
                        rows[:b]+[dict(rows[b],last_ordinal=True)]+rows[c:]):
            with self.assertRaises(ValueError):
                list(diagnostics.expand_activity(changed))


class SatDurations(TestCase):
    def test_varying_sat_durations_preserve_two_commands_without_repeating_sectors(self):
        from disktest import diagnostics
        from disktest.sas_capture import station_digest
        from .test_sat_order import disk, open_order
        with disk() as (host,root,*_), open_order(host,root) as order:
            observations = order.owner.initial.observations[:2]
        def sample(n):
            rows = tuple(encode_reply(replace(r,duration_ms=1 + (n+j)%2)) for j,r in enumerate(observations))
            return dict(ordinal=n,ticket=1,scope="private",idle=True,evidence=station_digest(rows)), None, rows
        inputs = [sample(n) for n in range(1,1025)]
        rows = record(inputs)
        self.assertEqual(list(diagnostics.expand_activity(rows)),json.loads(json.dumps(inputs)))
        self.assertLess(len(json.dumps(rows)),len(json.dumps(inputs))//50)
        changed = next(r for r in rows if r["event"]=="activity-repeat")
        changed["timings_ms"][0].append(0)
        with self.assertRaises(ValueError):
            list(diagnostics.expand_activity(rows))


class CorroboratedDurations(TestCase):
    def test_five_command_polls_preserve_mode_and_both_port_logs_in_order(self):
        from disktest.diagnostics import expand_activity
        from disktest.sas_capture import station_digest
        from .test_sas_phy import current, log

        def poll(n):
            def timed(name,body,offset):
                return encode_reply(replace(reply(name,body),duration_ms=(n+offset)%13))
            wire = (timed("request-sense",QUIET,1),timed("ports",log(),2),
                    timed("phy-control",current(),3),timed("ports",log(),4))
            witness = dict(ordinal=n,ticket=2,scope="private",idle=True,evidence=station_digest(wire))
            return witness,timed("diagnostics",history(),0),wire

        inputs = [poll(i) for i in range(1,129)]
        rows = record(inputs)
        self.assertEqual(list(expand_activity(rows)),json.loads(json.dumps(inputs)))
        self.assertEqual(sum(e["event"]=="activity" for e in rows),1)
        group, = [e for e in rows if e["event"]=="activity-repeat"]
        self.assertEqual(group["durations_ms"],[(n+k)%13 for n in range(2,129) for k in range(5)])
        self.assertEqual(list(expand_activity([dict(rows[0],schema=3)]+rows[1:])),json.loads(json.dumps(inputs)))
        for schema in (1,2):
            with self.assertRaises(ValueError):
                list(expand_activity([dict(rows[0],schema=schema)]+rows[1:]))
        for invalid in (group["durations_ms"][:-1],group["durations_ms"][:381]):
            changed = [dict(e,durations_ms=invalid) if e is group else e for e in rows]
            with self.assertRaises(ValueError):
                list(expand_activity(changed))

    def test_dispatch_identity_durations_are_bound_to_the_actual_command_group(self):
        from disktest.diagnostics import expand_activity
        from disktest.sas_capture import station_digest
        from disktest.simulation.host_fixture import PAGES
        from .test_sas_phy import current, log
        for disputed in (False,True):
            payloads = [("diagnostics",history()),("request-sense",QUIET),("ports",log())]
            if disputed:
                payloads.extend((("phy-control",current()),("ports",log())))
            payloads.extend(zip(("inquiry","serial","identity","characteristics","capacity"),PAGES))
            width = len(payloads)
            def poll(n):
                head,*wire = [encode_reply(replace(reply(name,data),duration_ms=(n+j)%17))
                              for j,(name,data) in enumerate(payloads)]
                witness = dict(ordinal=n,ticket=5,scope="private",idle=True,evidence=station_digest(wire))
                return witness,head,tuple(wire)
            with self.subTest(width=width):
                inputs = [poll(i) for i in range(1,129)]
                rows = record(inputs)
                self.assertEqual(list(expand_activity(rows)),json.loads(json.dumps(inputs)))
                self.assertEqual(sum(r["event"]=="activity" for r in rows),1)
                compressed, = [r for r in rows if r["event"]=="activity-repeat"]
                self.assertEqual(len(compressed["durations_ms"]),127*width)
                for old in (1,2,3):
                    with self.assertRaises(ValueError):
                        list(expand_activity([dict(rows[0],schema=old)]+rows[1:]))
                source, = [r for r in rows if r["event"]=="activity"]
                station = source["station"]
                station[-2],station[-1] = station[-1],station[-2]
                source["witness"]["evidence"] = station_digest(station)
                with self.assertRaises(ValueError):
                    list(expand_activity(rows))

    def test_long_identification_transfer_does_not_change_timing_order(self):
        from disktest.sas_capture import timing_width
        from disktest.sas_wire import identity_command
        names = ("request-sense","ports","inquiry","serial","identity","characteristics","capacity")
        head = encode_reply(reply("diagnostics",history()))
        station = [encode_reply(reply(name,b"x")) for name in names]
        for size in (255,256,1024,65535):
            command,allocation = identity_command(size)
            row = replace(reply("identity",b"x"),command=command,requested=allocation,resid=allocation-1)
            station[4] = encode_reply(row)
            self.assertEqual(timing_width(head,station),8)
            for bad in (0,True,255.0,size+1,65536):
                station[4] = encode_reply(replace(row,requested=bad))
                self.assertEqual(timing_width(head,station),0)
