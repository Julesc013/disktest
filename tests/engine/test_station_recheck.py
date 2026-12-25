"""W14-03/04 A09/A17/A18. Diagnostics cannot revive an adverse recheck."""
from unittest import TestCase
from unittest.mock import Mock

from disktest.evidence import observer
from .test_direct_order import prepare
from .test_linux_station import connected, NO_VERIFY
from .test_sat_order import disk, identify, open_order, pages, threshold


class Recheck(TestCase):
    def reject(self, order, image, replies, key, changed, hook):
        ui = prepare(order,"verify",tail=True)
        original = replies[key]
        replies[key] = changed
        trace = Mock()
        if hook:
            callback = trace.commands.observe if hook=="count" else trace.event
            callback.side_effect = OSError("observer lost")
        token = observer.set(trace)
        try:
            with self.assertRaises((OSError,ValueError)):
                order.start(ui,ui.preview)
        finally:
            observer.reset(token)
            replies[key] = original
        if hook:
            callback.assert_called_once()
        else:
            trace.event.assert_called_once()
            row = trace.event.call_args.kwargs["batch"]
            self.assertEqual(row["phase"], "recheck")
            self.assertIn(changed.hex(), [r[2 if key=="status" else 1] for r in row["replies"]])
        self.assertFalse(order.owner._active)
        with self.assertRaises(PermissionError):
            order.start(ui,ui.preview)
        self.assertIsNone(order.session)
        self.assertFalse(any(image.read_bytes()))

    def test_sas_support_change_precedes_diagnostics(self):
        for hook in ("count", "event", None):
            with self.subTest(hook=hook), connected() as (order,image,lease,state,issued):
                self.reject(order,image,state,"supported",NO_VERIFY,hook)

    def test_sat_health_and_identity_precede_diagnostics(self):
        for key,changed in (("log-3",pages(pending=1)[1]), ("status",threshold()),
                            ("identify",identify(32,serial="Other"))):
            for hook in ("count", "event", None):
                with self.subTest(key=key,hook=hook), disk() as (host,root,image,_,data,issued), \
                        open_order(host,root) as order:
                    self.reject(order,image,data,key,changed,hook)


class IdleHistory(TestCase):
    """One contrary reply must outlive a second clean read of the same endpoint."""
    def test_exit_agrees_with_the_saved_review_after_a_late_diagnostic(self):
        from disktest.controls import Command
        from disktest.evidence import replay
        from disktest.execution import control
        from disktest.simulation.direct_fixture import entry, page
        from .test_direct_order import run
        for late in (False, True):
            with self.subTest(late=late), connected(blocks=32) as (order, _, _, state, _):
                session = run(order, prepare(order, "verify", tail=True))
                self.assertEqual(session.decision().grade, "PASS")
                if late:
                    state["diagnostics"] = page(entry(7, code=1, address=2, sense=(3, 17, 0)))
                self.assertIs(control(session, Command.EXIT), not late)
                self.assertIs(session.closed, not late)
                self.assertIs(session.lost, late)
                saved = replay(order.recorder.directory, session.journal_witness)
                self.assertTrue(saved.verified)
                review = saved.history.review
                self.assertEqual(review.method, "custody" if late else "exit")
                self.assertEqual(review.decision, session.decision())
                self.assertEqual(review.decision.grade, None if late else "PASS")

    def test_diagnostic_changes_withdraw_before_reporting_or_retry_at_start(self):
        from disktest.simulation.direct_fixture import entry, page
        from .test_sas_link import BUSY
        failed = page(entry(7,code=1,address=2,sense=(3,17,0)))
        for reply,callback in ((failed,None),(failed,"count"),(page(entry(0,code=1)),"activity"),
                               (page(entry(15,code=1,hours=0)),None),(page()[:-1],None),(BUSY,None)):
            key = "request-sense" if reply==BUSY else "diagnostics"
            with self.subTest(key=key,reply=reply[:14],callback=callback), \
                    connected(blocks=32) as (order,image,_,state,calls):
                ui = prepare(order,"verify")
                clean = state[key]
                state[key] = reply
                trace = Mock()
                at_callback = []
                def interrupted(*args,**kwargs):
                    if calls[-1]=="ports":
                        at_callback.append(order.owner._active)
                        raise OSError("recorder unavailable")
                if callback:
                    hook = trace.commands.observe if callback=="count" else trace.activity
                    hook.side_effect = interrupted
                token = observer.set(trace)
                try:
                    with self.assertRaises(OSError):
                        order.start(ui,ui.preview)
                finally:
                    observer.reset(token)
                if callback:
                    self.assertEqual(at_callback,[False])
                else:
                    saved = trace.activity.call_args
                    self.assertEqual(saved.kwargs["station"][0][1] if key=="request-sense"
                                     else saved.args[1][1],reply.hex())
                state[key] = clean
                with self.assertRaises(PermissionError):
                    order.start(ui,ui.preview)
                self.assertFalse(order.owner._active)
                self.assertIsNone(order.session)
                self.assertFalse(any(image.read_bytes()))

    def test_failed_self_test_during_either_continuation_check_cannot_disappear(self):
        from io import BytesIO, StringIO
        from unittest.mock import patch
        from disktest import workflow
        from disktest.controls import Command
        from disktest.execution import control
        from disktest.report import export_prefix, verify_saved_report
        from disktest.simulation.direct_fixture import entry, page
        from .test_direct_order import step
        from .test_sas_phy import current, log, sequence
        failure = page(entry(7,code=1,address=2,sense=(3,17,0)))
        for position in (2,4,None):
            issue = {"ports":sequence(log(8),log()),"phy-control":current()} if position!=2 else None
            with self.subTest(position=position), connected(blocks=32,issue=issue) as (order,image,_,state,_):
                ui = prepare(order,"verify",tail=True)
                s = order.start(ui,ui.preview)
                self.assertEqual(step(order,s),"baseline")
                self.assertTrue(control(s,Command.END))
                self.assertEqual([step(order,s),step(order,s)],["verify","post"])
                calls = []
                def observation():
                    calls.append(1)
                    return failure if len(calls)==position else page()
                state["diagnostics"] = observation
                with patch.object(workflow,"say"), patch.object(workflow,"show_panel"), \
                        patch.object(workflow,"confirmation",return_value="approve") as confirm:
                    self.assertEqual(workflow.retry(s,"reopen"),position is None)
                    self.assertEqual(confirm.call_count,int(position!=2))
                    if position:
                        self.assertFalse(workflow.retry(s,"reopen"))
                        self.assertTrue(s.lost)
                        self.assertFalse(any(image.read_bytes()))
                        self.assertEqual(s.surface.coverage.count("compared"),0)
                        self.assertNotEqual(s.decision().grade,"PASS")
                    else:
                        while s.choose(s.clock).method!="review":
                            step(order,s)
                        self.assertEqual(s.surface.coverage.count("compared"),32)
                        self.assertEqual(s.decision().grade,"PASS")
                        self.assertTrue(control(s,Command.EXIT))
                folder = order.recorder.directory
                out = StringIO()
                export_prefix(folder,s.journal_witness,out,native=order.recorder)
                verify_saved_report(folder,BytesIO(out.getvalue().encode()),incomplete=bool(position))


class LiveIdentity(TestCase):
    """Linux metadata and the cached VPD stay put while the held disk changes."""
    @staticmethod
    def changed(name,seen,enabled=lambda:True):
        import ctypes
        from unittest.mock import patch
        from disktest import sas_wire
        submit = sas_wire._submit

        def altered(fd,header):
            status = submit(fd,header)
            raw = ctypes.string_at(header.cmdp,header.cmd_len)
            for key,offset,value in (("capacity",12,3),("identity",15,0x99),("inquiry",35,ord("9")),
                                     ("serial",6,ord("X")),("characteristics",5,0x21)):
                if raw==sas_wire.COMMANDS[key][0] and enabled():
                    seen.append(key)
                    if name==key:
                        ctypes.memset(header.dxferp+offset,value,1)
            return status
        return patch.object(sas_wire,"_submit",altered)

    def test_cached_host_cannot_close_over_a_new_live_identity_or_protection(self):
        from io import BytesIO, StringIO
        from disktest.controls import Command
        from disktest.execution import control
        from disktest.report import export_prefix, verify_saved_report
        from .test_direct_order import run
        for name in ("capacity","identity","serial","inquiry","characteristics","supported",None):
            with self.subTest(field=name), connected(blocks=32) as (order,_,_,state,_):
                s = run(order,prepare(order,"verify",tail=True))
                self.assertEqual(s.decision().grade,"PASS")
                if name=="supported":
                    state[name] = NO_VERIFY
                seen = []
                with self.changed(name,seen):
                    self.assertEqual(s.review_binding(s.clock),name is None)
                if name:
                    self.assertFalse(order.owner._active)
                    self.assertTrue(s.lost)
                    self.assertIsNone(s.decision().grade)
                    self.assertFalse(s.review_binding(s.clock))
                else:
                    self.assertEqual(seen,["inquiry","serial","identity","characteristics","capacity"])
                    self.assertTrue(control(s,Command.EXIT))
                out = StringIO()
                folder = order.recorder.directory
                export_prefix(folder,s.journal_witness,out,native=order.recorder)
                verify_saved_report(folder,BytesIO(out.getvalue().encode()),incomplete=bool(name))

    def test_live_protection_change_at_either_reopen_decision_blocks_every_write(self):
        from unittest.mock import patch
        from disktest import workflow
        from disktest.controls import Command
        from disktest.execution import control
        from .test_direct_order import step
        for when in ("entry","approval"):
            with self.subTest(when=when), connected(blocks=32) as (order,image,_,_,_):
                ui = prepare(order,"verify",tail=True)
                s = order.start(ui,ui.preview)
                self.assertEqual(step(order,s),"baseline")
                self.assertTrue(control(s,Command.END))
                self.assertEqual([step(order,s),step(order,s)],["verify","post"])
                seen = []
                hook = self.changed("capacity",seen)
                def approve(*args,**kwargs):
                    if when=="approval":
                        hook.start()
                    return "approve"
                if when=="entry":
                    hook.start()
                try:
                    with patch.object(workflow,"say"), patch.object(workflow,"show_panel"), \
                            patch.object(workflow,"confirmation",side_effect=approve) as confirm:
                        self.assertFalse(workflow.retry(s,"reopen"))
                        self.assertEqual(confirm.call_count,int(when=="approval"))
                finally:
                    hook.stop()
                self.assertIn("capacity",seen)
                self.assertTrue(s.lost)
                self.assertFalse(order.owner._active)
                self.assertEqual(order.owner.submitted_bytes,0)
                self.assertFalse(any(image.read_bytes()))

    def test_selected_identity_must_survive_the_final_write_or_firmware_gate(self):
        from disktest.simulation.direct_fixture import Station
        from .test_direct_diagnostic import start
        from .test_direct_order import step, launch
        for firmware in (False,True):
            for field in ("identity","capacity",None):
                device = Station() if firmware else None
                with self.subTest(firmware=firmware,field=field), connected(
                        blocks=32,firmware=device) as (order,image,_,_,_):
                    if firmware:
                        s = start(order,device)
                    else:
                        ui = prepare(order,"verify",tail=True)
                        s = order.start(ui,ui.preview)
                    self.assertEqual(step(order,s),"baseline")
                    t = launch(s)
                    self.assertEqual(t.action.method,"short-self-test" if firmware else "write")
                    seen = []
                    # The pre-start identity has already been collected when
                    # the firmware owner claims its single dispatch.
                    with self.changed(field,seen,lambda:not firmware or s._diagnostic is not None):
                        if firmware:
                            poll = order.submit(t,s.clock)
                            self.assertEqual(len(device.commands),int(field is None))
                            self.assertEqual(bool(poll),field is None)
                        else:
                            with order.transfer(t,lambda:False) as job:
                                job.poll(s.clock)
                            self.assertEqual(any(image.read_bytes()),field is None)
                    self.assertIn(field or "capacity",seen)
                    if field:
                        self.assertFalse(order.owner._active)
                        self.assertTrue(s.lost)
                        self.assertEqual(order.owner.submitted_bytes,0)
                        self.assertIsNone(s.decision().grade)
