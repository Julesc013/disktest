"""Screen evidence checker must reject wrong/missing/rehashed evidence."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import check_screen_coverage_rc5 as checker


class ScreenEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / checker.REGISTER.parent).mkdir(parents=True)
        (self.root / checker.REGISTER).write_text("screen_id\nS01\nS02\n")
        self.doc = {"schema": 1, "screens": [{"screen_id": "S01", "evidence": [{
            "catalog": "startup", "case": "fixture", "frame": "fixture-review.png",
            "tokens": ["Exact safe review", "No"]}], "remaining": ""},
            {"screen_id": "S02", "evidence": [], "remaining": "Unexecuted state"}]}
        self.raw = b"Exact safe review [No]: "
        self.view = "Exact safe review [No]: "
        for key, (directory, manifest) in checker.CATALOGS.items():
            path = self.root / directory
            path.mkdir(parents=True, exist_ok=True)
            if key == "startup":
                self.startup, self.manifest_path = path, path / manifest
            else:
                (path / manifest).write_text('{"cases":[]}')
        self.write()
        self.patch = mock.patch.object(checker, "verify_runtime_binding")
        self.patch.start(); self.addCleanup(self.patch.stop)

    def write(self):
        (self.root / checker.MAP).write_text(json.dumps(self.doc))
        (self.startup / "fixture.ansi.txt").write_bytes(self.raw)
        (self.startup / "fixture-review.viewport.txt").write_text(self.view)
        self.manifest_path.write_text(json.dumps({"cases": [{"name": "fixture", "images": [
            {"file": "fixture-review.png", "source_end_byte": len(self.raw),
             "source_sha256": hashlib.sha256(self.raw).hexdigest(),
             "viewport_sha256": hashlib.sha256(self.view.encode()).hexdigest()}]}]}))

    def test_current_version_tokens_never_change_historical_downgrade(self):
        tokens = ['disktest @CURRENT_VERSION@', 'installed disktest-@CURRENT_PACKAGE_VERSION@', 'disktest 0.9.0-rc.4']
        self.assertEqual(checker.resolve_current_tokens(tokens, '0.9.0-rc.8'),
                         ['disktest 0.9.0-rc.8', 'installed disktest-0.9.0rc8', 'disktest 0.9.0-rc.4'])
        self.assertEqual(checker.resolve_current_tokens(tokens, '1.0.0'),
                         ['disktest 1.0.0', 'installed disktest-1.0.0', 'disktest 0.9.0-rc.4'])

    def test_rc12_requires_all_changed_outcomes_without_replacing_any_frames(self):
        root = Path(__file__).resolve().parents[1] / "docs/0.9.0"
        rows = json.loads((root / "rc10/screen-evidence.json").read_text(encoding="utf-8"))["screens"]
        changes = json.loads((root / "rc12/screen-markers.json").read_text(encoding="utf-8"))
        def markers():
            return {(r["screen_id"], item["case"]): item["tokens"] for r in rows for item in r["evidence"]}
        count = sum(len(r["evidence"]) for r in rows)
        checker.rc12_markers(rows, changes)
        actual = markers()
        self.assertEqual(count, sum(len(r["evidence"]) for r in rows))
        for case, reason in (("cancelled", "Operator confirmed quit"), ("eof", "Input ended")):
            tokens = " ".join(actual["S32", "diagnostic-exception-" + case])
            self.assertIn("CANCELLED", tokens)
            self.assertIn(reason, tokens)
            self.assertIn("No qualification stage started", tokens)
        self.assertIn("INCOMPLETE — Testing interrupted", " ".join(actual["S67", "managed-rc10-job-cancel"]))
        self.assertEqual(len(changes), 5)
        for bad in (changes + changes[:1], [dict(changes[0], screen="S99")],
                    [dict(changes[0], tokens=[])], [dict(changes[0], tokens=[" "])]):
            with self.assertRaisesRegex(ValueError, "screen expectation"):
                checker.rc12_markers(rows, bad)

    def test_rc13_text_uses_resume_default_and_preserves_historical_markers(self):
        source = Path(__file__).resolve().parents[1] / "docs/0.9.0"
        mapping = json.loads((source / "rc10/screen-evidence.json").read_text(encoding="utf-8"))
        markers = json.loads((source / "rc12/screen-markers.json").read_text(encoding="utf-8"))
        expected = [("S60", "debug-active-80x40-paused.png"),
                    ("S60", "debug-active-80x40-review.png"),
                    ("S72", "debug-active-80x40-paused.png")]
        evidence = self.root / "evidence"
        for catalog, (_, filename) in checker.CATALOGS.items():
            (evidence / catalog).mkdir(parents=True)
            (evidence / catalog / filename).write_text('{"cases": []}')
        retained = {(item["screen"], item["frame"]) for item in markers} | set(expected)
        rows, cases = [], {}
        for row in mapping["screens"]:
            bindings = [item for item in row["evidence"] if (row["screen_id"], item["frame"]) in retained]
            if not bindings:
                continue
            rows.append(dict(row, evidence=bindings))
            for binding in bindings:
                identity = binding["catalog"], binding["case"]
                frame = Path(binding["frame"]).with_suffix(".viewport.txt").name
                tokens = next((item["tokens"] for item in markers if item["screen"] == row["screen_id"] and
                               item["frame"] == binding["frame"]), binding["tokens"])
                content = "\n".join(tokens).replace("Resume this run [No]", "Resume this run [Yes]")
                captures = cases.setdefault(identity, {})
                captures[frame] = captures.get(frame, "") + content + "\n"
        for (catalog, case), frames in cases.items():
            folder = evidence / catalog
            raw = "\n".join(frames.values()).encode("utf-8")
            (folder / (case + ".ansi.txt")).write_bytes(raw)
            path = folder / checker.CATALOGS[catalog][1]
            manifest = json.loads(path.read_text(encoding="utf-8"))
            captures = []
            for frame, content in frames.items():
                viewport = folder / frame
                viewport.write_text(content, encoding="utf-8")
                captures.append(dict(file=frame, viewport_sha256=checker.sha(viewport),
                                     source_end_byte=len(raw), source_sha256=hashlib.sha256(raw).hexdigest()))
            manifest["cases"].append(dict(name=case, images=captures))
            path.write_text(json.dumps(manifest), encoding="utf-8")
        (self.root / checker.REGISTER).write_text("screen_id\n" + "\n".join(row["screen_id"] for row in rows))
        for version, name, content in (("rc10", "screen-evidence.json", dict(mapping, screens=rows)),
                                       ("rc12", "screen-markers.json", markers)):
            path = self.root / "docs/0.9.0" / version / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(content), encoding="utf-8")
        overlay = source / "rc13/screen-markers.json"
        if overlay.exists():
            path = self.root / "docs/0.9.0/rc13/screen-markers.json"
            path.parent.mkdir()
            path.write_bytes(overlay.read_bytes())
        with mock.patch.object(checker, "runtime_declarations", return_value={"VERSION": "0.9.0-rc.12"}):
            with self.assertRaisesRegex(ValueError, "Semantic markers missing.*S60"):
                checker.verify(self.root, require_complete=True, text_evidence=evidence)
        with mock.patch.object(checker, "runtime_declarations", return_value={"VERSION": "0.9.0-rc.13"}):
            report = checker.verify(self.root, require_complete=True, text_evidence=evidence)
        self.assertEqual(report["semantic_frame_bindings"], len(retained))

    def test_explicit_gaps_are_not_complete(self):
        report = checker.verify(self.root)
        self.assertEqual(report["registered_screens"], 2)
        self.assertEqual(report["with_representative_frames"], 1)
        self.assertEqual(report["closed_screen_contracts"], 1)
        with self.assertRaisesRegex(ValueError, "outstanding"):
            checker.verify(self.root, require_complete=True)

    def test_rehashed_wrong_view_or_transcript_cannot_pass(self):
        for raw, view in ((self.raw, "Different screen"), (b"Different actual transcript", self.view)):
            with self.subTest(raw=raw, view=view):
                self.raw, self.view = raw, view
                self.write()
                with self.assertRaisesRegex(ValueError, "Semantic markers"):
                    checker.verify(self.root)

    def test_missing_duplicate_and_unexecuted_closed_state_rejected(self):
        original = json.loads(json.dumps(self.doc))
        cases = [original["screens"][:1], [original["screens"][0]]*2,
                 [original["screens"][0], dict(original["screens"][1], remaining="")]]
        for rows in cases:
            self.doc["screens"] = rows
            self.write()
            with self.assertRaises(ValueError):
                checker.verify(self.root)


if __name__ == "__main__":
    unittest.main()
