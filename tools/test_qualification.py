"""Independent adverse controls on the current release receipt."""
from copy import deepcopy
from pathlib import Path
import sys
from unittest import TestCase,main

sys.path.insert(0,str(Path(__file__).resolve().parent))


class CurrentQualification(TestCase):
    def test_split_suite_keeps_groups_and_refuses_lost_repeated_or_failed_cases(self):
        import io
        import unittest
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        from tests.run_suite_08 import EvidenceTestResult, part, summary, combine

        class Sample(TestCase):
            def test_ok(self):
                pass

            def test_other(self):
                pass

            def test_failure(self):
                with self.subTest(case=1):
                    self.fail("deliberate control")

        runner = unittest.TextTestRunner(stream=io.StringIO(),resultclass=EvidenceTestResult)
        def execute(slot, last="test_other"):
            suite = unittest.TestSuite([unittest.TestSuite([Sample("test_ok")]),
                                        unittest.TestSuite([Sample(last)])])
            return summary(runner.run(part(suite,slot,2)))

        first, second = execute(0), execute(1)
        ids = {Sample(key).id() for key in ("test_ok", "test_other")}
        good = combine([first,second], ids)
        self.assertTrue(good["suite_successful"] and good["test_outcomes_complete_and_unique"])
        self.assertEqual(good["test_methods_run"],2)
        for incomplete in ([first], [first,first], [second,first,second]):
            self.assertFalse(combine(incomplete, ids)["test_outcomes_complete_and_unique"])
        failed = combine([first,execute(1,"test_failure")],None)
        self.assertFalse(failed["suite_successful"])
        self.assertEqual(failed["failure_entries"],1)
        self.assertEqual({r["status"] for r in failed["test_outcomes"]},{"failed","passed"})

    def test_complete_foreground_schedule_with_both_types_of_failure(self):
        from qualify_candidate import check_journeys
        rows = [dict(pairs=n,adverse=bad,reports=n-int(bad),pss_kib=1,close_s=0.1,
                     max_bytes=dict(log=4,debug=3,archive=2),intake_s=1,execute_s=0.1)
                for n in (1,8,12,16) for bad in ((False,True) if n>1 else (False,))]
        check_journeys(rows)
        for bad in (rows[:-1],rows[::-1],rows+rows[:1],None):
            with self.assertRaises(ValueError):
                check_journeys(bad)
        for key,value in (("adverse",1),("reports",16),("pairs",12),("pss_kib",0),
                          ("max_bytes",{}),("intake_s",-1),("close_s",float("nan"))):
            bad = deepcopy(rows)
            bad[-1][key] = value
            with self.assertRaises(ValueError):
                check_journeys(bad)

    def test_interrupt_cannot_flush_the_end_of_the_approval_record(self):
        from operator_gallery import _first_interrupt

        class Terminal:
            def __init__(self, suffix):
                self.queue = b" Order     Approved" + suffix
                self.signals = []

            def expect(self, token):
                data, matched, self.queue = self.queue.partition(token)
                if not matched:
                    raise AssertionError("gallery waited beyond the approval")
                return data

            def send(self, key):
                self.signals.append((key, self.queue))

        for line in (b"  revision 1\r\n", b"  revision\r\n1\r\n",
                     b"  revision\x1b[0m\r\n\x1b[1m1\x1b[0m\r\n"):
            with self.subTest(line=line):
                panel = Terminal(line)
                _first_interrupt(panel)
                self.assertEqual(panel.signals, [(b"\x03", b"")])

        for line in (b"  revision 11\r\n", b"  revision\r\n2\r\n"):
            panel = Terminal(line)
            with self.assertRaises(ValueError):
                _first_interrupt(panel)
            self.assertEqual(panel.signals, [])

    def test_review_gallery_records_exact_distinct_approved_orders(self):
        from operator_gallery import CASES, check_gallery, verify_gallery
        import hashlib
        material = []
        for index,(transport,step,width,height) in enumerate(CASES):
            text = ("Drive selection Select drive "+transport+" Quality Order "+str(index)+" Brand on order Test plan Long step "
                    +step.title()+" Approval required Destructive Start or change Apply Start or change Approved "
                    "revision 1 Paused Controls Paused Controls Paused Controls Resume OK Final health Assessment Result PASS Review action")
            material.append(dict(transport=transport,step=step,width=width,height=height,screen=text,
                                 report=hashlib.sha256(str(index).encode()).hexdigest()))
        passed = verify_gallery(material)
        check_gallery(passed)
        for name in ("Approved","Paused","Resume","Final health","Result PASS","Review action","Destructive"):
            bad = deepcopy(material)
            bad[0]["screen"] = bad[0]["screen"].replace(name,"")
            with self.assertRaises(ValueError):
                verify_gallery(bad)
        for key,value in (("report",passed[1]["report"]),("screen","c"*63),("width",80.5),("height",0),("step","smart")):
            bad = deepcopy(passed)
            bad[0][key] = value
            with self.assertRaises(ValueError):
                check_gallery(bad)
        for bad in (passed[:-1],passed[::-1],passed+passed[:1],None):
            with self.assertRaises(ValueError):
                check_gallery(bad)

    def test_stale_or_borrowed_application_attachment(self):
        from qualify_candidate import check_identity
        from source_metadata import runtime_binding
        from assemble_validation import digest
        root = Path(__file__).resolve().parents[1]
        commit = "f"*40
        version = "0.9.0-rc.19"
        package = {"commit":commit}
        record = dict(schema=4,version=version,commit=commit,runtime_sha256=digest(root/"run.py"),
                      physical_qualification_performed=False,package=package,**runtime_binding(root),
                      workflow_url="https://github.com/Julesc013/disktest/actions/runs/1234")
        self.assertEqual(check_identity(root,record,version,commit,package),"1234")
        for field,value in (("physical_qualification_performed",0),("physical_qualification_performed",True),
                            ("runtime_tree_sha256","0"*64),("runtime_sha256",None),("commit","a"*40),
                            ("version","0.9.0-rc.13"),("schema",3),("package",{}),
                            ("workflow_url","https://github.com/other/disktest/actions/runs/1234")):
            with self.assertRaises(ValueError):
                check_identity(root,dict(record,**{field:value}),version,commit,package)


if __name__=="__main__":
    main()
