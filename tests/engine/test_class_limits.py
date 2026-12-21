"""A01–A04/A09/A16. Synthetic byte budgets are never station approval."""
from dataclasses import replace
import json
from unittest import TestCase

from .bench import HDD, SSD, ORDER, RULES
from disktest.policy import plan
from disktest.model import LayoutObservation, LayoutState
from disktest.session import Session


def limits():
    rules = json.loads(RULES)
    rules["schema"] = 2
    del rules["retry_write_blocks"], rules["stability_seconds"]
    hdd, ssd = (rules["profiles"][key] for key in ("hdd", "ssd"))
    del ssd["write_limit_blocks"], ssd["full_write_blocks"]
    hdd.update(sample_bytes=8192, retry_bytes=4096, principal_write_bytes=131072, stability_seconds=30)
    ssd.update(sample_bytes=4096, retry_bytes=0, principal_write_bytes=0, stability_seconds=60)
    return rules


def resolve(target, rules, **edits):
    return plan(target, replace(ORDER, **edits), json.dumps(rules),
                layout=LayoutObservation(target, LayoutState.BLANK))


class ClassAllowances(TestCase):
    def test_same_bytes_independent_of_geometry_and_media(self):
        for unit in (512, 4096):
            for original in (HDD, SSD):
                target = replace(original, logical=unit)
                reviewed = resolve(target, limits())
                self.assertFalse(reviewed.transfer)
                reviewed.validate()
                row = limits()["profiles"][target.media]
                self.assertEqual(reviewed.write_limit_blocks*unit, row["sample_bytes"])
                self.assertEqual(reviewed.retry_write_blocks*unit, row["retry_bytes"])
                self.assertEqual(reviewed.full_write_blocks*unit, row["principal_write_bytes"])
                self.assertEqual(reviewed.stability_seconds, row["stability_seconds"])
                self.assertEqual(bool(resolve(target, limits(), tail_sample=True).transfer),
                                 target.media == "ssd" and unit == 4096)

    def test_no_inherited_principal_or_rounding_up_and_no_reused_approval(self):
        for original in (HDD, SSD):
            target = replace(original, logical=4096)
            for mode in ("write", "verify"):
                for delta in (-4096, 0):
                    rules = limits()
                    rules["profiles"][target.media]["principal_write_bytes"] = 131072+delta
                    chosen = resolve(target, rules, long_step=mode)
                    self.assertEqual(bool(chosen.transfer), delta < 0)
            changed = limits()
            previous = resolve(target, changed)
            changed["profiles"][target.media]["retry_bytes"] += 4096
            revised = resolve(target, changed)
            self.assertNotEqual(previous.scope_digest, revised.scope_digest)
            with self.assertRaises(PermissionError):
                Session(revised).approve(previous)
            for field in ("retry_bytes", "sample_bytes", "principal_write_bytes"):
                unequal = limits()
                unequal["profiles"][target.media][field] += 512
                self.assertTrue(resolve(target, unequal).transfer)

    def test_no_partial_hybrid_or_untyped_limits(self):
        for media in ("hdd", "ssd"):
            for name, invalid in (("retry_bytes", False), ("sample_bytes", 0),
                                  ("principal_write_bytes", 2**63), ("retry_bytes", -1),
                                  ("write_limit_blocks", 1), ("stability_seconds", 0),
                                  ("retry_bytes", None)):
                rules = limits()
                row = rules["profiles"][media]
                if invalid is None:
                    del row[name]
                else:
                    row[name] = invalid
                with self.subTest(name=name, invalid=invalid), self.assertRaises(ValueError):
                    resolve(HDD, rules)
        for key in ("retry_write_blocks", "stability_seconds"):
            rules = limits()
            rules[key] = 1
            with self.assertRaises(ValueError):
                resolve(HDD, rules)


class DirectClassOrders(TestCase):
    def test_explicit_solid_state_modes_require_their_own_allowances_and_evidence(self):
        from .test_operator_entry import invoke
        from pathlib import Path
        from tempfile import TemporaryDirectory
        for mode in ("auto", "read", "write", "verify", "smart"):
            with self.subTest(mode=mode), TemporaryDirectory() as root:
                args = ("--fixture", "sas-direct-ssd-extended", "--scripted", mode, "--report",
                        "--tail-sample", "--short-test", "--keep-native", "--keep-evidence", "records")
                proc = invoke(root, *args)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertIn(b"Result  PASS", proc.stdout)
                self.assertIn(b"Sample limit  8192 bytes  Retry limit  0 bytes", proc.stdout)
                self.assertIn(b"Charged samples  8192 bytes  Charged retries  0 bytes", proc.stdout)
                self.assertIn(b"Written principal  %d bytes" % (524288 if mode in ("write", "verify") else 0),
                              proc.stdout)
                self.assertIn(b"Successful reads  %d bytes  Successful readback  %d bytes" % (
                    524288 if mode in ("read", "auto") else 0, 524288 if mode == "verify" else 0), proc.stdout)
                self.assertIn(b"SSD wear warning  50% used", proc.stdout)
                self.assertEqual(invoke(root, "--verify-report", "records", data=proc.stdout).returncode, 0)
                rows = [json.loads(line) for line in Path(root, "records", "sas.jsonl").read_bytes().splitlines()]
                self.assertEqual([r["method"] for r in rows if r["phase"] == "accepted"],
                                 ["short-self-test"]+["extended-self-test"]*(mode == "smart"))
                self.assertEqual([r["method"] for r in rows if "spare" in r],
                                 ["intake", "baseline", "wear", "post"])

    def test_no_implicit_ssd_authority_from_a_workload_name(self):
        from disktest.simulation.direct_fixture import trial, SolidStation
        from unittest.mock import patch
        from disktest import sas_order
        for use_legacy, principal, remove in ((True, 65536, None), (False, 65024, None),
                                               (False, 65536, "observe_activity"),
                                               (False, 65536, "observe_spare")):
            with self.subTest(legacy=use_legacy, amount=principal, missing=remove), \
                    trial(ssd=True, external=SolidStation()) as (order, image, _, _, _, _, acquire):
                station = order.owner.station
                configuration = limits()
                configuration["revision"] = station.profile.policy
                configuration["profiles"]["ssd"]["principal_write_bytes"] = principal
                expanded = replace(station.profile, workloads=("auto", "write", "verify"))
                external = SolidStation()
                if remove:
                    setattr(external, remove, None)
                proposed = replace(station, profile=expanded, exclusion=external,
                                   rules=station.rules if use_legacy else json.dumps(configuration))
                with patch.object(sas_order, "STATIONS", (proposed,)), self.assertRaises(PermissionError):
                    proposed.check(order.drive)
                self.assertFalse(any(image.read_bytes()))


class VisibleExposure(TestCase):
    def test_amounts_and_time_survive_preview_reapproval_and_serialisation(self):
        from .bench import GOOD
        from disktest.evidence import _body, _History, _record
        from disktest.operator_io import lines, _workload
        from disktest.records import Preview, RevisedWork

        disk = replace(SSD, blocks=129, logical=512)
        for ceiling, interval, mode in ((66048, 30, "verify"), (132096, 7200, "verify"), (0, 2, "read")):
            with self.subTest(ceiling=ceiling, interval=interval):
                cfg = limits()
                cfg["profiles"]["ssd"].update(principal_write_bytes=ceiling, stability_seconds=interval)
                proposal = resolve(disk, cfg, long_step=mode)
                self.assertFalse(proposal.transfer)
                preview = Preview.from_plan("a"*32, proposal, GOOD)
                revised = RevisedWork.from_plan(proposal, 2)
                restored = _record(_body(preview))
                _History().accept(restored)
                self.assertEqual(restored, preview)
                for human in (True, False):
                    for rows in (list(lines(restored, "debug", 1, human=human)), list(_workload(revised, human))):
                        amount = 66048 if mode == "verify" else 0
                        self.assertIn("Principal write  %d bytes  Limit  %d bytes" % (amount, ceiling), rows)
                        self.assertIn("Recovery observation  %d seconds" % interval, rows)
                for edits in (dict(principal_write_limit=-1), dict(principal_write_limit=511),
                              dict(stability_seconds=True), dict(stability_seconds=86401)):
                    with self.assertRaises(ValueError):
                        _History().accept(replace(preview, **edits))

    def test_old_evidence_keeps_its_original_projection(self):
        from .bench import GOOD
        from disktest.evidence import _body, _record
        from disktest.operator_io import lines
        from disktest.records import Preview
        original = Preview.from_plan("a"*32, resolve(HDD, limits()), GOOD)
        fields = json.loads(_body(original))
        for key in ("principal_write_limit", "stability_seconds"):
            fields["value"].pop(key, None)
        payload = json.dumps(fields, separators=(",", ":"), sort_keys=True).encode()
        old = _record(payload)
        self.assertEqual(_body(old), payload)
        self.assertFalse(any("Recovery observation" in line for line in lines(old, "debug", 1)))
