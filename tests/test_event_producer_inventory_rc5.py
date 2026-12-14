"""Source-bound static inventory is not runtime test coverage or authority."""
import gzip
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import inventory_event_producers_rc5 as producer_audit


class EventProducerInventoryRC5(unittest.TestCase):
    def make_fixture(self, source):
        temporary = tempfile.TemporaryDirectory(prefix="disktest-event-inventory-")
        self.addCleanup(temporary.cleanup)
        path = Path(temporary.name)
        (path / "run.py").write_text(source, encoding="utf-8")
        return path

    def test_literal_nested_fields_and_mutated_local_shapes_are_distinct(self):
        root = self.make_fixture("""
def example(ui, selected, extra):
    payload = {"step": selected, "nested": {"observed": 2}}
    if selected:
        payload["conditional"] = True
    payload.update(reason="held", **extra)
    ui.event("stage.synthetic", payload, "debug")
    ui.event("target.synthetic", {"authority": False, **extra}, "display")
""")
        result = producer_audit.inventory(root)
        stage = result["kinds"]["stage.synthetic"]
        self.assertEqual(stage["literal_fields"], [])
        self.assertEqual(set(stage["possible_local_fields"]),
                         {"step", "nested", "nested.observed", "conditional", "reason"})
        self.assertTrue(stage["dynamic_payloads"])
        target = result["kinds"]["target.synthetic"]
        self.assertEqual(target["literal_fields"], ["authority"])
        self.assertEqual(len(target["dynamic_payloads"]), 1)
        self.assertFalse(result["unknown_call_sites"])

    def test_unclassified_dynamic_emit_and_alias_are_not_silently_omitted(self):
        root = self.make_fixture("""
def example(ui, other, name):
    other.event("maybe", {})
    ui.event(name, {"authority": False})
    callback = ui.event
    callback("indirect", {})
    method = getattr(ui, name)
    ui.text("known")
    ui.text("projection", log=False)
""")
        result = producer_audit.inventory(root)
        self.assertEqual(len(result["unknown_call_sites"]), 3)
        self.assertEqual(len(result["unknown_indirect_references"]), 1)
        self.assertEqual(result["counts"]["explicit-projection-only"], 1)
        self.assertEqual(result["counts"]["indirect-ui"], 1)
        process = subprocess.run([sys.executable, "-B", str(ROOT / "tools/inventory_event_producers_rc5.py"),
            "--root", str(root), "--require-classified"], capture_output=True, text=True, timeout=30)
        self.assertEqual(process.returncode, 1)
        self.assertEqual(len(json.loads(process.stdout)["unknown_call_sites"]), 3)

    def test_exact_source_mutation_invalidates_even_a_nonproducer_change(self):
        root = self.make_fixture('ui.event("known", {"safe": False})\n')
        first = producer_audit.inventory(root)
        receipt = root / "receipt.json.gz"
        receipt.write_bytes(gzip.compress(producer_audit.encode(first), mtime=0))
        command = [sys.executable, "-B", str(ROOT / "tools/inventory_event_producers_rc5.py"),
                   "--root", str(root), "--verify", str(receipt), "--require-classified"]
        self.assertEqual(subprocess.run(command, capture_output=True, timeout=30).returncode, 0)
        with (root / "run.py").open("a") as stream:
            stream.write("# source identity changed\n")
        second = producer_audit.inventory(root)
        self.assertNotEqual(first["runtime_tree_sha256"], second["runtime_tree_sha256"])
        self.assertEqual(first["kinds"], second["kinds"])
        self.assertNotEqual(subprocess.run(command, capture_output=True, timeout=30).returncode, 0)

    def test_current_code_owners_and_envelope_material_fields(self):
        document = producer_audit.inventory(ROOT)
        self.assertFalse(document["unknown_call_sites"], document["unknown_call_sites"])
        self.assertFalse(document["unknown_indirect_references"], document["unknown_indirect_references"])
        self.assertGreaterEqual(len(document["kinds"]), 50)
        envelope, = document["envelopes"]
        self.assertEqual(set(envelope["literal_fields"]), {"schema", "session", "sequence",
            "event_id", "target_epoch", "time_utc", "monotonic_seconds", "kind",
            "category", "command_id", "payload"})
        kinds = document["kinds"]
        read_events = [row for row in document["calls"] if row["receiver"] == "engine.ui"
                       and row["api"] == "event"]
        self.assertCountEqual([kind for row in read_events for kind in row["event_kinds"]],
                              ["incident.subdivision", "incident.subdivision",
                               "incident.window-planned", "incident.window-observed"])
        self.assertIn("data", kinds["command.output"]["literal_fields"])
        self.assertIn("evidence_finalization_error", kinds["command.terminal"]["possible_local_fields"])
        self.assertIn("reason", kinds["internal_io.terminal"]["possible_local_fields"])
        self.assertIn("operation_authorization", kinds["settings.selection"]["literal_fields"])
        seen = {field for shape in kinds["settings.selection"]["reviewed_owner_shapes"] for field in shape.get("literal_fields", [])}
        self.assertTrue({"name", "default", "origin", "material_plan_parameter"} <= seen)
        capacity = [shape for shape in kinds["capacity.readcap16"]["reviewed_owner_shapes"] if "fields" in shape]
        self.assertIn("capacity.logical_bytes", capacity[0]["fields"])
        self.assertTrue(document["counts"]["emergency"])
        self.assertEqual(document["counts"]["retained-ledger-only"], 1)
        self.assertEqual(document["counts"]["paired-ledger-update"], 3)
        self.assertIn("verified_target_context", kinds["observation.attribution"]["possible_local_fields"])
        self.assertTrue(kinds["doctor.report"]["dynamic_payloads"])
        self.assertTrue(kinds["doctor.report"]["reviewed_owner_shapes"])


if __name__ == "__main__":
    unittest.main()
