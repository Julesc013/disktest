"""A04/A07/A12/A17–A19. Redacted prior captures are parser inputs only."""
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from .bench import Bench, HDD, ORDER, RULES
from .test_guarded_dispatch import scope
from disktest.assessment import Capture
from disktest.binding import guard
from disktest.evidence import new_journal, replay
from disktest.health_provider import Channel, Frame, Route
from disktest.intake import Intake
from disktest.model import Health

ROOT = Path(__file__).resolve().parents[2]/"tests"/"fixtures"/"field_06"
FIELDS = ((5, "Reallocated_Sector_Ct"), (197, "Current_Pending_Sector"),
          (187, "Reported_Uncorrect"), (198, "Offline_Uncorrectable"), (199, "UDMA_CRC_Error_Count"))


def pair(name):
    bodies = [(ROOT/("ata_hdd_%s_%s.json" % (name, suffix))).read_bytes() for suffix in ("initial", "latest")]
    data = json.loads(bodies[0])
    target = replace(HDD, identity=data["serial_number"], blocks=data["user_capacity"]["blocks"],
                     logical=data["logical_block_size"])
    route = Route("sat", "test-port", 1, "trial-epoch", data["model_name"], data["firmware_version"])
    return target, route, bodies


def acquire(s, channel, raw, now):
    t = s.launch(s.choose(now), s.plan.target, now)
    at = Capture(s.plan.target, s.evidence_scope, t.sequence, "response-%d" % t.sequence, now, now)
    answer = channel.receive(Frame(channel.route, at, t, raw), now=now)
    s.settle(t, answer, now)
    return answer


def fields(route):
    from disktest.health_provider import DiskAttributes
    return DiskAttributes(route.model, route.firmware, FIELDS, "logical-blocks")


class AtaDisk(TestCase):
    def test_opaque_historical_captures_bind_separately_and_survive_replay(self):
        for name in ("a", "b"):
            target, route, bodies = pair(name)
            live = scope()
            root_node = next(row for row in live.graph.blocks if row.device == live.device)
            graph = replace(live.graph, blocks=tuple(replace(row, identity=target.identity,
                             instance=target.instance) if row is root_node else row for row in live.graph.blocks))
            live = replace(live, graph=graph, target=target)
            with self.subTest(name=name), TemporaryDirectory() as folder, \
                    guard(folder, lambda: live) as held, new_journal(folder) as journal:
                ui = Intake(RULES, allow_writes=True, session_id="field-replay", binding=held, journal=journal)
                ui.answer(target)
                ui.answer(Health(0, 0))
                for answer in (ORDER.number, ORDER.brand, "none", "approve"):
                    ui.answer(answer)
                s = ui.session
                channel = Channel(s, route, attributes=fields(route))
                response = acquire(s, channel, bodies[0], 0)
                self.assertEqual(response.result, "ok")
                self.assertEqual((response.counters.remapped, response.counters.pending,
                                  response.counters.uncorrected, response.health.non_medium), (0, 0, 0, 0))
                state = replay(folder, s.journal_witness)
                self.assertTrue(state.verified)
                self.assertEqual(state.history.review.counter.domain, channel.domain)
                self.assertIsNone(state.history.review.decision.grade)
                self.assertEqual(s.gaps(), ((0, target.blocks),))

    def test_comparable_pair_and_single_field_contradictions(self):
        target, route, bodies = pair("a")
        for problem in ("stable", "remap", "pending", "uncorrected", "offline", "crc", "model", "active",
                        "capacity", "absent", "format", "protocol", "missing-peak", "foreign"):
            with self.subTest(problem=problem):
                b = Bench(target)
                b.layout = False
                b.admit()
                s = b.session
                channel = Channel(s, route, attributes=fields(route))
                acquire(s, channel, bodies[0], 0)
                # The remainder of the surface work is explicitly simulated.
                b.expect("write flush compare zero flush verify")
                data = json.loads(bodies[1])
                values = {r["id"]:r for r in data["ata_smart_attributes"]["table"]}
                if problem in ("remap", "pending", "uncorrected", "offline", "crc"):
                    key = dict(remap=5, pending=197, uncorrected=187, offline=198, crc=199)[problem]
                    values[key]["raw"]["value"] = 1
                elif problem == "absent":
                    data["ata_smart_attributes"]["table"].remove(values[5])
                elif problem == "format":
                    values[5]["name"] = "Other_Metric"
                elif problem == "model":
                    data["model_name"] += "-different"
                elif problem == "active":
                    data["ata_smart_data"]["self_test"]["status"]["value"] = 241
                elif problem == "capacity":
                    data["user_capacity"]["blocks"] -= 1
                elif problem == "protocol":
                    data["device"]["protocol"] = "SCSI"
                elif problem == "missing-peak":
                    values[5]["raw"]["value"] = 7
                    data["ata_smart_attributes"]["table"].remove(values[197])
                raw = {"stable":bodies[1], "foreign":pair("b")[2][1]}.get(problem, json.dumps(data).encode())
                acquire(s, channel, raw, 1)
                self.assertEqual(s.decision().grade, "PASS" if problem == "stable" else None)
                if problem == "remap":
                    self.assertIn("media-growth", s.decision().missing)
                if problem == "pending":
                    self.assertIn("pending-defects", s.decision().missing)
                if problem == "crc":
                    self.assertIn("path", s.decision().missing)
                if problem == "missing-peak":
                    self.assertIn("native-warning", s.decision().missing)

    def test_no_generic_attribute_or_unit_inference(self):
        target, route, _ = pair("a")
        b = Bench(target)
        b.admit()
        calibrated = fields(route)
        for invalid in (None, replace(calibrated, units="bytes"), replace(calibrated, fields=FIELDS[:3]),
                        replace(calibrated, fields=FIELDS[:-1]+(FIELDS[0],)),
                        replace(calibrated, firmware="other")):
            with self.assertRaises(ValueError):
                Channel(b.session, route, attributes=invalid)

    def test_unusable_status_does_not_erase_an_observed_ata_change(self):
        for name in ("a", "b"):
            target, route, bodies = pair(name)
            for defect in ("support", "status", "test", "null", "duplicate"):
                for field in (5, 187, 197, 198, 199):
                    with self.subTest(pair=name, defect=defect, field=field):
                        b = Bench(target)
                        b.layout = False
                        b.admit()
                        s = b.session
                        channel = Channel(s, route, attributes=fields(route))
                        acquire(s, channel, bodies[0], 0)
                        b.expect("write flush compare zero flush verify")
                        data = json.loads(bodies[1])
                        table = data["ata_smart_attributes"]["table"]
                        next(row for row in table if row["id"] == field)["raw"]["value"] = 7
                        if defect == "support":
                            del data["smart_support"]
                        elif defect == "status":
                            del data["smart_status"]
                        elif defect == "test":
                            del data["ata_smart_data"]["self_test"]
                        elif defect == "null":
                            data["ata_smart_data"]["self_test"]["status"] = None
                        else:
                            table.append(table[0])
                        partial = acquire(s, channel, json.dumps(data).encode(), 0)
                        self.assertNotEqual(partial.result, "ok")
                        b.expect("wait")
                        acquire(s, channel, bodies[1], b.now)
                        self.assertIsNone(s.decision().grade)
                        self.assertIn("native-warning", s.decision().missing)

    def test_a_clean_partial_needs_a_fresh_complete_reply_but_no_false_incident(self):
        target, route, bodies = pair("b")
        for defect in ("status", "missing-attribute", "unsupported", "duplicate", "truncated-status"):
            with self.subTest(defect=defect):
                b = Bench(target)
                b.layout = False
                b.admit()
                s = b.session
                channel = Channel(s, route, attributes=fields(route))
                acquire(s, channel, bodies[0], 0)
                b.expect("write flush compare zero flush verify")
                data = json.loads(bodies[1])
                table = data["ata_smart_attributes"]["table"]
                if defect == "status":
                    del data["smart_status"]
                elif defect == "unsupported":
                    del data["smart_support"]
                elif defect == "duplicate":
                    table.append(table[0])
                elif defect == "missing-attribute":
                    table.remove(next(r for r in table if r["id"] == 198))
                else:
                    data["ata_smart_data"]["self_test"]["status"] = None
                partial = acquire(s, channel, json.dumps(data).encode(), 0)
                self.assertNotEqual(partial.result, "ok")
                self.assertIsNone(s.decision().grade)
                b.expect("wait")
                acquire(s, channel, bodies[1], b.now)
                self.assertEqual(s.decision().grade, "PASS")
