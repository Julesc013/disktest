"""Route capture verifier checks semantic boundaries, not only artifact hashes."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import source_metadata
import verify_route_gallery_rc5 as verifier
from verify_route_gallery_rc5 import verify_observation
from test_rc5_control_verification import fixture_png


class RouteObservationTests(unittest.TestCase):
    def test_current_config_journey_proves_four_destinations_and_nondefault_origin(self):
        def check(values):
            raw = json.dumps({"schema_version": 4, "preferences": values}).encode()
            verify_observation("config-template", 0, raw, b"", version="0.9.0-rc.10")
        complete = dict(read_depth=8, operator_log_dir="", internal_debug_dir="",
                        recovery_state_dir="", qualification_report_dir="")
        check(complete)
        for field in complete:
            with self.subTest(field=field), self.assertRaises(ValueError):
                check({key: value for key, value in complete.items() if key != field})
        with self.assertRaises(ValueError):
            verify_observation("config-valid", 0, b"Only settings are validated; no device selected", b"",
                               version="0.9.0-rc.10")

    def test_disabled_setup_investigation_records_a_single_typed_refusal(self):
        import copy
        import subprocess
        from selector_gallery_cases_rc5 import verify_review_events

        tool = Path(__file__).resolve().parents[1] / "tools/capture_selector_fixture_rc5.py"
        with tempfile.TemporaryDirectory() as cwd:
            path = Path(cwd) / "fixture.events.jsonl"
            result = subprocess.run([sys.executable, "-I", "-S", "-B", str(tool),
                                     "health-gap-refused", "--events", str(path)], cwd=cwd,
                                    capture_output=True, text=True, timeout=90)
            self.assertEqual(result.returncode, 0, result.stderr)
            rows = [json.loads(line) for line in path.read_text().splitlines()]
        events = [row for row in rows if row["kind"] == "recovery.transition"]
        self.assertEqual([row["payload"]["state"] for row in events], ["proposed", "not-admitted"])
        self.assertEqual(events[1]["payload"]["reason_code"], "disabled")
        name = "review-health-gap-refused"
        verify_review_events(name, rows, verifier.require)
        for alteration in ({"reason_code": "declined"}, {"state": "attempted"},
                           {"state": "reserved"}, {"route_id": "different"}):
            changed = copy.deepcopy(rows)
            changed[events[1]["sequence"] - 1]["payload"].update(alteration)
            with self.subTest(alteration=alteration), self.assertRaises(ValueError):
                verify_review_events(name, changed, verifier.require)
        missing = [row for row in rows if row is not events[1]]
        for sequence, row in enumerate(missing, 1):
            row["sequence"] = sequence
        with self.assertRaises(ValueError):
            verify_review_events(name, missing, verifier.require)

    def test_machine_document_requires_single_document_and_no_target_access(self):
        valid = {"report_type": "host_capability_inventory", "target_accessed": False,
                 "operation_authorization": False}
        raw = json.dumps(valid).encode()
        self.assertEqual(verify_observation("doctor-json", 0, raw, b"diagnostic"), raw)
        for changed in (dict(valid, target_accessed=True), dict(valid, operation_authorization=True)):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                verify_observation("doctor-json", 0, json.dumps(changed).encode(), b"")
        with self.assertRaises(ValueError):
            verify_observation("doctor-json", 0, raw+raw, b"")

    def test_guard_refusal_must_use_declared_exit_and_stream(self):
        raw = b"DiskTest source is incomplete: extract the entire source bundle."
        self.assertEqual(verify_observation("source-incomplete", 125, b"", raw), raw)
        for status, out, err in ((0,b"",raw),(125,b"polluted",raw),(125,raw,b"")):
            with self.subTest(status=status,out=out), self.assertRaises(ValueError):
                verify_observation("source-incomplete",status,out,err)

    def test_inspect_must_not_start_workload(self):
        raw = b"SIMULATION\nNo qualification workload was started\n"
        verify_observation("inspect",0,raw,b"")
        with self.assertRaises(ValueError):
            verify_observation("inspect",0,raw+b"Stage 1/3",b"")

    def test_current_version_rules_cover_entry_delivery_and_python_package_output(self):
        for version, package in (("0.9.0-rc.6", "0.9.0rc6"), ("0.9.0-rc.7", "0.9.0rc7"), ("0.9.0-rc.8", "0.9.0rc8"), ("0.9.0", "0.9.0"), ("1.0.0", "1.0.0")):
            with self.subTest(version=version):
                raw = ("disktest " + version + "\n").encode()
                for name in ("source-version", "pyz-relocated-version", "extracted-source-version",
                             "managed-version", "managed-custom-version", "wheel-version", "sdist-version"):
                    self.assertEqual(verify_observation(name, 0, raw, b"", version=version), raw)
                    for wrong in (b"disktest 0.9.0-rc.5\n", raw.rstrip() + b"0\n"):
                        with self.subTest(name=name, wrong=wrong), self.assertRaises(ValueError):
                            verify_observation(name, 0, wrong, b"", version=version)
                for name in ("wheel-install", "wheel-reupgrade"):
                    output = ("Successfully installed disktest-" + package).encode()
                    verify_observation(name, 0, output, b"", version=version)
                    with self.assertRaises(ValueError):
                        verify_observation(name, 0, b"Successfully installed disktest-0.9.0rc5", b"", version=version)
                self.assertIn("0.9.0-rc.4", verifier.route_rules(version)["managed-old-version"][3][0])
                self.assertIn("0.9.0rc4", verifier.route_rules(version)["wheel-downgrade"][3][0])
                from delivery_formats import format_schema
                if format_schema(version) == 2:
                    verify_observation("source-noargs", 2,
                        ("DISKTEST " + version + " Administrator access required to start; No disk command was run").encode(),
                        b"", version=version)
                    with self.assertRaises(ValueError):
                        verify_observation("source-noargs", 130, b"Log level; Input ended", b"", version=version)
                elif verifier.text_transcripts(version):
                    verify_observation("source-noargs", 130,
                        ("DISKTEST " + version + " Log level; Input ended; no further work was approved; No qualification stage started").encode(),
                        b"", version=version)
                    with self.assertRaises(ValueError):
                        verify_observation("source-noargs", 0, b"PASS", b"", version=version)
                else:
                    verify_observation("source-noargs", 2,
                        ("DISKTEST " + version + " administrator access required; No disk command was run").encode(),
                        b"", version=version)

    def test_current_suite_schema_requires_exact_successful_method_witnesses(self):
        from verify_release08 import verify_suite_outcomes
        def require(condition,message):
            if not condition:raise ValueError(message)
        for schema in (2,3):
            valid={"schema":schema,"test_methods_run":2,"test_outcomes_complete_and_unique":True,
                   "test_outcomes":[{"test_id":"fixture.one","status":"passed"},
                                    {"test_id":"fixture.two","status":"skipped"}]}
            verify_suite_outcomes(valid,require)
            for changed in ([valid["test_outcomes"][0]]*2,
                            [{"test_id":"fixture.one","status":"passed"},{"test_id":"fixture.two","status":"failed"}],
                            valid["test_outcomes"][:1]):
                with self.subTest(schema=schema,changed=changed), self.assertRaises(ValueError):
                    verify_suite_outcomes(dict(valid,test_outcomes=changed),require)


class RouteGalleryCurrentSourceTests(unittest.TestCase):
    """Synthetic verifier protocol fixtures, never actual capture evidence."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="disktest-route-gate-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        for name, text in {"run.py": "# synthetic source; never execute\n",
                           "source/disktest/__init__.py": "",
                           "source/disktest/engine.py": "raise RuntimeError('do not execute')\n"}.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        for name in verifier.INPUTS:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("# synthetic generator input; never execute\n")
        # Exercise exact binding and all artifact checks on one complete unit
        # case. Production keeps the entire code-owned route catalogue.
        real_rules = verifier.route_rules
        rule_patch = mock.patch.object(verifier, "route_rules", side_effect=lambda version:
                                      {"source-version": real_rules(version)["source-version"]})
        rule_patch.start()
        self.addCleanup(rule_patch.stop)

    def source_version(self, version):
        (self.root / "source/disktest/version.py").write_text("VERSION = " + repr(version) + "\n")

    def fixture(self, version="0.9.0-rc.6"):
        self.source_version(version)
        directory = self.root / verifier.DIRECTORY
        directory.mkdir(parents=True, exist_ok=True)
        raw = ("disktest " + version + "\n").encode()
        view = raw + b"\n" * 39
        images = [{"file": "source-version.png", "source_sha256": verifier.digest(raw),
                   "viewport_sha256": verifier.digest(view), "source_end_byte": len(raw),
                   "pixel_width": 80, "pixel_height": 40}]
        files = []
        for name, data in (("source-version.stdout", raw), ("source-version.stderr", b""),
                           ("source-version.ansi.txt", raw), ("source-version.png", fixture_png(80)),
                           ("source-version.viewport.txt", view)):
            (directory / name).write_bytes(data)
            files.append({"file": name, "bytes": len(data), "sha256": verifier.digest(data)})
        binding = source_metadata.runtime_binding(self.root)
        manifest = {"schema": 1, "version": version, **binding,
                    "physical_target_operations": 0, "source_commit": "a" * 40,
                    "build_runtime_tree_sha256": binding["runtime_tree_sha256"],
                    "generator_inputs": {name: verifier.digest((self.root / name).read_bytes()) for name in verifier.INPUTS},
                    "ordinary_account": True,
                    "managed_checks": {name: True for name in ("operator_file_preserved", "preview_no_prefix",
                                                               "fresh_uninstalled_status", "shell_profiles_preserved")},
                    "cases": [{"name": "source-version", "scope": "target-free", "exit_status": 0,
                               "command": ["python3", "-I", "-S", "run.py", "--version"],
                               "files": files, "images": images}]}
        self.manifest = directory / "route-manifest.json"
        self.manifest.write_text(json.dumps(manifest))
        return manifest

    def test_expanded_versions_cannot_skip_missing_gallery(self):
        for version in ("0.9.0-rc.5", "0.9.0-rc.6", "0.9.0", "1.0.0"):
            self.source_version(version)
            with self.subTest(version=version), self.assertRaisesRegex(ValueError, "requires its route gallery"):
                verifier.verify_route_gallery(self.root, version)
        self.source_version("0.9.0-rc.4")
        self.assertEqual(verifier.verify_route_gallery(self.root, "0.9.0-rc.4"), {"status": "not-applicable"})

    def test_current_manifest_version_runtime_and_generator_are_required(self):
        for version in ("0.9.0-rc.6", "0.9.0", "1.0.0"):
            with self.subTest(version=version):
                manifest = self.fixture(version)
                result = verifier.verify_route_gallery(self.root, version)
                self.assertEqual((result["status"], result["cases"]), ("passed", 1))
                manifest["version"] = "0.9.0-rc.5"
                self.manifest.write_text(json.dumps(manifest))
                with self.assertRaisesRegex(ValueError, "scope/schema"):
                    verifier.verify_route_gallery(self.root, version)
                self.fixture(version)
                (self.root / "source/disktest/extra.py").write_text("# new runtime " + version + "\n")
                with self.assertRaisesRegex(ValueError, "current runtime"):
                    verifier.verify_route_gallery(self.root, version)
                self.fixture(version)
                (self.root / "tools/capture_routes_rc5.py").write_text("# changed generator " + version + "\n")
                with self.assertRaisesRegex(ValueError, "generator inputs changed"):
                    verifier.verify_route_gallery(self.root, version)

    def test_requested_older_version_cannot_skip_current_source_gate(self):
        self.source_version("0.9.0-rc.6")
        with self.assertRaisesRegex(ValueError, "authored runtime"):
            verifier.verify_route_gallery(self.root, "0.9.0-rc.4")
