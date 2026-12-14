"""T10-58. Independent eight-request handover and adverse accounting cases."""
import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from verify.handover import reconcile


class BatchHandoverTests(unittest.TestCase):
    def setUp(self):
        self.requests = [{"id": name} for name in (
            "healthy", "recovered", "rejected", "restricted", "slow", "cancelled", "tool", "crashed")]
        self.observations = []
        self.jobs = {}
        self.cases = {}
        for number, request in enumerate(self.requests, 1):
            name = request["id"]
            key = "%032x" % number
            observation = dict(id=name, job_id=key, custody="settled", witness="operator-" + name)
            if name == "slow":
                observation.update(custody="active", supervisor="bench-a", next_check="next observation")
            if name == "crashed":
                observation.update(custody="lost")
            if name == "restricted":
                observation.update(restriction="authority")
            if name in ("cancelled", "tool", "crashed"):
                self.cases[name] = {"incident": "review-" + name, "first_divergence": "command launch",
                                    "containment": "no retry", "owner": "fixture", "next": "replay"}
            self.observations.append(observation)
            if name == "crashed":
                continue
            verdict = {"healthy": "PASS", "recovered": "PASS", "rejected": "FAIL", "restricted": "STOP",
                       "slow": None, "cancelled": "DISKTEST ERROR", "tool": "DISKTEST ERROR"}[name]
            self.jobs[key] = self.job(key, verdict, number)

    def job(self, key, verdict, number):
        decision = {"job_id": key, "decision_id": "%064x" % number,
                    "result": {"verdict": verdict, "category": "recovered" if number == 2 else ""}}
        return {"job_id": key, "status": "closed" if verdict else "incomplete",
                "records_verified": number * 12, "decision": decision if verdict else None,
                "outstanding_commands": [] if verdict else ["running"], "outstanding_local_io": [],
                "stage_terminals": [], "operation_authorization": False, "target_accessed": False,
                "accepted_runtime_coverage": False}

    def run_audit(self):
        return reconcile(self.requests, self.observations, self.cases, self.jobs.get)

    def test_fast_and_hold_require_consistent_exit_and_keep_identity(self):
        key = self.observations[0]["job_id"]
        for verdict, disposition, code in (("PASS · FAST", "pass-fast", 5), ("HOLD", "hold", 6)):
            decision = self.jobs[key]["decision"]
            decision["result"].update(verdict=verdict, disposition=disposition, exit_code=code)
            row = self.run_audit()["rows"][0]
            self.assertEqual((row["state"], row["decision_id"]), (verdict, decision["decision_id"]))
            decision["result"]["exit_code"] = 0
            self.assertEqual(self.run_audit()["rows"][0]["state"], "disputed")

    def test_slow_completion_and_successful_retry_cannot_remove_failed_request(self):
        first = self.run_audit()
        self.assertEqual(first["counts"], {"PASS": 2, "FAIL": 1, "STOP": 1, "active": 1, "DISKTEST ERROR": 3})
        self.assertEqual(first["investigation_gaps"], [])
        self.assertFalse(first["promotion_ready"])
        slow = self.observations[4]
        slow["custody"] = "settled"
        self.jobs[slow["job_id"]] = self.job(slow["job_id"], "PASS", 5)
        self.requests.append({"id": "retry", "retry_of": "tool"})
        key = "%032x" % 9
        self.jobs[key] = self.job(key, "PASS", 9)
        self.observations.append(dict(id="retry", job_id=key, custody="settled", witness="operator-retry"))
        second = self.run_audit()
        self.assertEqual(second["counts"], {"PASS": 4, "FAIL": 1, "STOP": 1, "DISKTEST ERROR": 3})
        self.assertEqual(len(second["rows"]), 9)
        self.assertEqual(second["rows"][-1]["retry_of"], "tool")
        self.assertEqual(second["rows"][6]["incident"], "review-tool")
        self.assertEqual(second["rows"][7]["decision_id"], "")
        self.assertFalse(second["operation_authorization"])

    def test_missing_witness_missing_receipt_and_unconfirmed_loss_never_produce_drive_truth(self):
        self.observations.pop(0)
        self.jobs.pop(self.observations[0]["job_id"])
        self.observations[1]["custody"] = "unknown"
        result = self.run_audit()
        self.assertEqual([r["state"] for r in result["rows"][:3]], ["unaccounted"] * 3)
        self.assertEqual(result["investigation_gaps"], ["healthy", "recovered", "rejected"])
        self.assertFalse(any(row["decision_id"] for row in result["rows"][:3]))

    def test_duplicate_or_orphan_keys_cannot_hide_a_missing_request(self):
        for new in ({"id": "healthy"}, {"id": "orphan", "retry_of": "missing"}):
            with self.subTest(new=new), self.assertRaises(ValueError):
                reconcile(self.requests + [new], self.observations, self.cases, self.jobs.get)
        self.observations[2]["job_id"] = self.observations[0]["job_id"]
        with self.assertRaises(ValueError):
            self.run_audit()

    def test_outage_is_not_an_authority_restriction_and_every_loss_needs_investigation(self):
        self.observations[3]["restriction"] = "missing-tool"
        self.cases["cancelled"]["first_divergence"] = ""
        self.cases.pop("crashed")
        result = self.run_audit()
        self.assertEqual(result["rows"][3]["state"], "disputed")
        self.assertEqual(result["investigation_gaps"], ["restricted", "cancelled", "crashed"])
        self.assertFalse(result["promotion_ready"])

    def test_reject_orphan_and_ambiguous_input_before_reading_a_job(self):
        for edit in (dict(id="orphan"), dict(job_id="../wrong"), dict(custody="succeeded")):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                reconcile(self.requests, self.observations[:-1] + [dict(self.observations[-1], **edit)],
                          self.cases, lambda key: self.fail("consulted job before checking roster"))
        with self.assertRaises(ValueError):
            reconcile(self.requests, self.observations, {"orphan": {}}, self.jobs.get)
        self.jobs["%032x" % 2]["decision"]["decision_id"] = "%064x" % 1
        with self.assertRaises(ValueError):
            self.run_audit()

    def test_closed_with_activity_or_invalid_inspection_is_disputed(self):
        key = self.observations[0]["job_id"]
        for delta in (dict(target_accessed=True), dict(operation_authorization=True), dict(torn_tail=True),
                      dict(decision=None), dict(outstanding_commands=["live"]), dict(job_id="other")):
            self.jobs[key] = dict(self.job(key, "PASS", 1), **delta)
            with self.subTest(delta=delta):
                first = self.run_audit()["rows"][0]
                self.assertEqual(first["state"], "disputed")
                self.assertFalse(first["decision_id"])

    def test_lost_claim_cannot_override_a_verified_receipt_or_unsupervised_job(self):
        self.observations[0]["custody"] = "lost"
        self.observations[4]["supervisor"] = ""
        self.observations[-1]["witness"] = ""
        result = self.run_audit()
        self.assertEqual(result["investigation_gaps"], ["healthy", "slow", "crashed"])
        self.assertEqual(result["counts"].get("DISKTEST ERROR"), 2)
        self.assertEqual(result["open_errors"], ["cancelled", "tool"])
        self.cases["cancelled"].update(cause="abort", prevention="safe pause", retest="cancel-1")
        self.assertEqual(self.run_audit()["open_errors"], ["tool"])
