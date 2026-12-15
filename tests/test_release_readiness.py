"""Reviewed release guards use disposable Git fixtures and a fake publisher.

All passing review records here are invented test data. No physical observation,
human approval, network call, product tag or real repository mutation occurs.
"""
import copy
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import release_readiness as readiness
from build_historical import RECOVERED
from support.publication import COMMIT, REPOSITORY, synthetic_local, publication
from support.product import ProductGitHub


class ReleaseReadinessTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="disktest-readiness-")
        self.addCleanup(temporary.cleanup)
        self.temporary = Path(temporary.name)
        self.root = self.temporary / "repo"
        self.root.mkdir()
        self.git("init", "-q")
        self.git("config", "user.name", "Synthetic release reviewer")
        self.git("config", "user.email", "fixture@example.invalid")
        self.write("README.md", "Synthetic reviewed input.\n")
        self.write(".github/workflows/fixture.yml", "# Tracked but not in the source package.\n")
        self.prepare("0.9.0-rc.5")

    def git(self, *arguments):
        return subprocess.run(["git", "-C", str(self.root)] + list(arguments),
                              check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def write_json(self, name, value):
        self.write(name, json.dumps(value, indent=2) + "\n")

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "Synthetic readiness fixture", "--allow-empty")

    def prepare(self, version, independent=False):
        self.version = version
        self.write("run.py", 'VERSION = "%s"\n' % version)
        runtime_digest = readiness.runtime_binding(self.root)["runtime_tree_sha256"]
        rows = []
        for gate in readiness.required_gates(version):
            components = readiness.STABLE_COMPONENTS if gate == "R5-G11" else (None,)
            entries = []
            for component in components:
                name = "docs/reviews/%s%s.json" % (gate, "-" + component if component else "")
                record = {"schema": 1, "document_type": readiness.EVIDENCE_TYPE,
                          "version": version, "runtime_tree_sha256": runtime_digest,
                          "gate": gate, "component": component, "status": "passed",
                          "evidence_refs": [{"reference": "synthetic:test-only-record",
                                             "sha256": hashlib.sha256(b"Synthetic test evidence").hexdigest()}]}
                if independent:
                    record["independent_review"] = {"kind": "subagent", "id": "fixture",
                                                    "source_commit": "a" * 40, "independent": True}
                self.write_json(name, record)
                ref = {"path": name, "sha256": hashlib.sha256((self.root / name).read_bytes()).hexdigest()}
                entries.append({"id": component, "status": "passed", "evidence": [ref]})
            row = {"id": gate, "status": "passed"}
            if gate == "R5-G11":
                row["components"] = entries
            else:
                row["evidence"] = entries[0]["evidence"]
            rows.append(row)
        self.record = {"schema": 1, "version": version,
                       "source": {"algorithm": readiness.ALGORITHM, "sha256": None}, "gates": rows}
        self.write_json(readiness.REGISTER, self.record)
        self.commit()
        self.seal()

    def seal(self, refresh=True):
        if refresh:
            self.record["source"] = readiness.reviewed_inputs(self.root)[0]
        self.write_json(readiness.REGISTER, self.record)
        self.commit()

    def check(self):
        return readiness.check_readiness(self.root, self.version)

    def replace_evidence(self, update):
        reference = self.record["gates"][0]["evidence"][0]
        name = reference["path"]
        evidence = json.loads((self.root / name).read_text())
        update(evidence)
        self.write_json(name, evidence)
        reference["sha256"] = hashlib.sha256((self.root / name).read_bytes()).hexdigest()
        self.commit()
        self.seal()

    def test_prerelease_requires_an_independent_reviewer_and_frozen_input(self):
        for version in ("0.9.0-rc.12", "1.0.0-beta.1"):
            with self.subTest(version=version):
                self.prepare(version)
                with self.assertRaisesRegex(readiness.ReadinessError, "independent"):
                    self.check()
                self.prepare(version, independent=True)
                self.assertEqual(self.check()["status"], "passed")
                for bad in ({"kind": "author"}, {"independent": False}, {"id": " "}, {"source_commit": "old"}):
                    self.replace_evidence(lambda evidence: evidence["independent_review"].update(bad))
                    with self.assertRaisesRegex(readiness.ReadinessError, "independent"):
                        self.check()
                    self.prepare(version, independent=True)
        self.prepare("0.9.0")
        self.assertIn("R5-G11", self.check()["gates"])

    def product(self):
        directory = self.temporary / "dist"
        directory.mkdir(exist_ok=True)
        local = synthetic_local(directory)
        candidate = "-" in self.version.split("+", 1)[0]
        local.update(version=self.version, tag="v" + self.version, root=str(self.root),
                     product="disktest", prerelease=candidate, make_latest=not candidate)
        branch = "release/disktest-" + self.version if candidate else "main"
        return local, branch, ProductGitHub(local)

    def test_version_policy_preserves_history_and_requires_stable_external_gate(self):
        known = frozenset(RECOVERED) | {
            "0.8.2", "0.8.3", "0.8.4", "0.8.5",
            "0.9.0-rc.1", "0.9.0-rc.2", "0.9.0-rc.3", "0.9.0-rc.4"}
        self.assertEqual(readiness.HISTORICAL_VERSIONS, known)
        for version in sorted(known):
            with self.subTest(version=version):
                self.assertEqual(readiness.required_gates(version), ())
                self.assertFalse(readiness.check_readiness(self.temporary / "absent", version)["required"])
        for version in ("0.9.0-rc.5", "0.9.0-rc.6", "1.0.0-rc.1", "0.9.0-rc.4+new"):
            self.assertEqual(readiness.required_gates(version), readiness.SOFTWARE_GATES)
        for version in ("0.9.0", "0.9.1", "1.0.0", "2.0.0"):
            self.assertEqual(readiness.required_gates(version), readiness.SOFTWARE_GATES + ("R5-G11",))
        for version in ("0.9", "0.9.0-rc.05", "0.9.0-rc..5", "09.0.0", None):
            with self.subTest(version=version), self.assertRaises(readiness.ReadinessError):
                readiness.required_gates(version)
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(readiness.main(["--root", str(self.root), "--check", "--version", ""]), 1)

    def test_unrecognized_older_versions_cannot_bypass_publication_review(self):
        for version in ("0.0.0", "0.6.0", "0.7.0", "0.8.999", "0.8.5+new",
                        "0.8.4-dev.1", "0.8.5-unknown", "0.9.0-rc.4+new"):
            with self.subTest(version=version):
                self.assertTrue(readiness.required_gates(version))
                local, unused, client = self.product()
                candidate = "-" in version.split("+", 1)[0]
                local.update(version=version, tag="v" + version,
                             prerelease=candidate, make_latest=not candidate)
                branch = "release/disktest-" + version if candidate else "main"
                with mock.patch.object(publication, "clean_snapshot", return_value=COMMIT):
                    with self.assertRaises(readiness.ReadinessError):
                        publication.publish_preflighted(REPOSITORY, local, branch, True, client)
                self.assertEqual(client.events, [])
                self.assertIsNone(client.tag)
                self.assertIsNone(client.release)

    def test_exact_candidate_review_passes_without_postpublication_gate(self):
        result = self.check()
        self.assertEqual(result["status"], "passed")
        self.assertEqual(result["gates"], list(readiness.SOFTWARE_GATES))
        self.assertEqual(result["stable_components"], [])
        self.assertNotIn("R5-G10", result["gates"])
        self.assertEqual(result["source"], self.record["source"])

    def test_register_only_commit_has_no_self_referential_fingerprint(self):
        before = readiness.reviewed_inputs(self.root)[0]
        first_commit = self.git("rev-parse", "HEAD")
        self.record["gates"] = list(reversed(self.record["gates"]))
        self.seal(refresh=False)
        self.assertNotEqual(first_commit, self.git("rev-parse", "HEAD"))
        self.assertEqual(before, readiness.reviewed_inputs(self.root)[0])
        self.assertEqual(self.check()["status"], "passed")

    def test_missing_duplicate_unknown_and_postpublication_gates_fail(self):
        original = copy.deepcopy(self.record)
        variants = [original["gates"][:-1], original["gates"] + [original["gates"][0]],
                    original["gates"] + [{"id": "R5-G99", "status": "passed", "evidence": []}],
                    original["gates"] + [{"id": "R5-G10", "status": "passed", "evidence": []}]]
        for rows in variants:
            with self.subTest(ids=[row["id"] for row in rows]):
                self.record = copy.deepcopy(original)
                self.record["gates"] = rows
                self.seal(refresh=False)
                with self.assertRaisesRegex(readiness.ReadinessError, "exactly the reviewed gates"):
                    self.check()

    def test_open_failed_blocked_and_waived_gates_cannot_publish(self):
        for status in ("open", "failed", "blocked", "unavailable", "waived", True):
            with self.subTest(status=status):
                self.record["gates"][0]["status"] = status
                self.seal(refresh=False)
                with self.assertRaisesRegex(readiness.ReadinessError, "not passed: R5-G1"):
                    self.check()

    def test_register_and_runtime_versions_must_both_match(self):
        self.record["version"] = "0.9.0-rc.4"
        self.seal(refresh=False)
        with self.assertRaisesRegex(readiness.ReadinessError, "register version"):
            self.check()
        with self.assertRaisesRegex(readiness.ReadinessError, "authored runtime"):
            readiness.check_readiness(self.root, "0.9.0-rc.6")

    def test_missing_and_stale_source_fingerprints_fail(self):
        for value in (None, "a" * 64):
            with self.subTest(value=value):
                self.record["source"]["sha256"] = value
                self.seal(refresh=False)
                with self.assertRaisesRegex(readiness.ReadinessError, "stale input fingerprint"):
                    self.check()

    def test_all_tracked_paths_modes_and_bytes_are_review_inputs(self):
        old = self.record["source"]
        self.write(".github/workflows/fixture.yml", "# Changed tracked workflow.\n")
        self.commit()
        self.assertNotEqual(old, readiness.reviewed_inputs(self.root)[0])
        with self.assertRaisesRegex(readiness.ReadinessError, "stale input fingerprint"):
            self.check()
        self.seal()
        old = self.record["source"]
        os.chmod(str(self.root / "run.py"), 0o755)
        self.commit()
        self.assertNotEqual(old, readiness.reviewed_inputs(self.root)[0])
        self.seal()
        old = self.record["source"]
        self.write("not-a-package-member.txt", "Still a tracked review input.\n")
        self.commit()
        self.assertNotEqual(old, readiness.reviewed_inputs(self.root)[0])

    def test_dirty_and_missing_tracked_inputs_fail(self):
        self.write("README.md", "Uncommitted change.\n")
        with self.assertRaisesRegex(readiness.ReadinessError, "[Dd]irty"):
            readiness.reviewed_inputs(self.root)
        (self.root / "README.md").unlink()
        with self.assertRaises((readiness.ReadinessError, readiness.PackageError)):
            self.check()

    def test_index_assume_unchanged_cannot_hide_dirty_bytes(self):
        self.git("update-index", "--assume-unchanged", "README.md")
        self.write("README.md", "Dirty bytes hidden from ordinary Git status.\n")
        self.assertEqual(self.git("status", "--porcelain", "--untracked-files=no"), b"")
        with self.assertRaisesRegex(readiness.ReadinessError, "Dirty release input bytes"):
            self.check()

    def test_chmod_between_observation_and_open_is_rejected(self):
        path = self.root / "README.md"
        entry = readiness.index_entries(self.root)[1]["README.md"]
        original_open = readiness.os.open
        def changed_open(name, flags, *args, **kwargs):
            if name == str(path):
                os.chmod(str(path), 0o755)
            return original_open(name, flags, *args, **kwargs)
        with mock.patch.object(readiness.os, "open", side_effect=changed_open):
            with self.assertRaisesRegex(readiness.ReadinessError, "changed while opening"):
                readiness.read_tracked(self.root, "README.md", entry)
        self.assertTrue(path.stat().st_mode & 0o111)

    def test_retained_json_growth_is_capped_during_read(self):
        path = self.root / "README.md"
        entry = readiness.index_entries(self.root)[1]["README.md"]
        original_fdopen = readiness.os.fdopen
        limit = 64
        reads = []
        class GrowingReader:
            def __init__(self, source):
                self.source = source
            def __enter__(self):
                return self
            def __exit__(self, *unused):
                self.source.close()
            def fileno(self):
                return self.source.fileno()
            def read(self, size):
                if not reads:
                    with path.open("ab") as writer:
                        writer.write(b"x" * (limit * 16))
                block = self.source.read(size)
                reads.append((size, len(block)))
                return block
        def growing_fdopen(descriptor, mode):
            return GrowingReader(original_fdopen(descriptor, mode))
        with mock.patch.object(readiness, "MAX_REVIEW_BYTES", limit), \
                mock.patch.object(readiness.os, "fdopen", side_effect=growing_fdopen):
            with self.assertRaisesRegex(readiness.ReadinessError, "JSON is too large"):
                readiness.read_tracked(self.root, "README.md", entry, retain=True)
        self.assertEqual(reads, [(limit + 1, limit + 1)])
        self.assertGreater(path.stat().st_size, limit)

    def test_tracked_symlink_is_rejected_even_after_commit(self):
        (self.root / "README.md").unlink()
        (self.root / "README.md").symlink_to("run.py")
        self.commit()
        with self.assertRaisesRegex(readiness.ReadinessError, "Nonregular tracked"):
            readiness.reviewed_inputs(self.root)

    def test_fifo_replacement_is_rejected_without_opening_or_blocking(self):
        (self.root / "README.md").unlink()
        os.mkfifo(str(self.root / "README.md"))
        with self.assertRaisesRegex(readiness.ReadinessError, "Nonregular release input"):
            readiness.reviewed_inputs(self.root)

    def test_metadata_symlink_and_fifo_are_rejected_before_parser_or_cli_version_read(self):
        path = self.root / "run.py"
        for kind in ("symlink", "fifo"):
            with self.subTest(kind=kind):
                path.unlink()
                if kind == "symlink":
                    path.symlink_to("README.md")
                else:
                    os.mkfifo(str(path))
                with mock.patch.object(readiness, "literal_declarations") as parser:
                    with self.assertRaises((readiness.ReadinessError, readiness.PackageError)):
                        self.check()
                    with contextlib.redirect_stderr(io.StringIO()):
                        self.assertEqual(readiness.main(["--root", str(self.root), "--check"]), 1)
                        self.assertEqual(readiness.main(["--root", str(self.root), "--fingerprint"]), 1)
                    parser.assert_not_called()

    def test_untracked_files_and_mtimes_do_not_change_binding(self):
        before = readiness.reviewed_inputs(self.root)[0]
        self.write("untracked.txt", "Not a published source member.\n")
        os.utime(str(self.root / "README.md"), (1234567890, 1234567890))
        self.assertEqual(before, readiness.reviewed_inputs(self.root)[0])
        self.assertEqual(self.check()["status"], "passed")

    def test_register_must_exist_and_be_tracked(self):
        self.git("rm", "--cached", readiness.REGISTER)
        self.git("commit", "-qm", "Synthetic untracked review")
        with self.assertRaisesRegex(readiness.ReadinessError, "must be tracked"):
            self.check()

    def test_duplicate_json_keys_and_prose_waiver_fields_fail(self):
        path = self.root / readiness.REGISTER
        path.write_text(path.read_text().replace('"schema": 1,', '"schema": 1, "schema": 1,', 1))
        self.commit()
        with self.assertRaisesRegex(readiness.ReadinessError, "Duplicate JSON key"):
            self.check()
        self.record["waiver"] = "All checks can be skipped"
        self.seal(refresh=False)
        with self.assertRaisesRegex(readiness.ReadinessError, "register schema"):
            self.check()

    def test_deep_json_is_a_normal_bounded_rejection(self):
        raw = b"[" * 10000 + b"0" + b"]" * 10000
        self.assertLess(len(raw), readiness.MAX_REVIEW_BYTES)
        with self.assertRaisesRegex(readiness.ReadinessError, "Invalid JSON"):
            readiness.load_json(raw, "synthetic deeply nested record")
        (self.root / readiness.REGISTER).write_bytes(raw)
        self.commit()
        error = io.StringIO()
        with contextlib.redirect_stderr(error):
            self.assertEqual(readiness.main(["--root", str(self.root), "--check"]), 1)
        self.assertIn("Release readiness rejected: Invalid JSON", error.getvalue())
        self.assertNotIn("Traceback", error.getvalue())

    def test_json_depth_limit_is_explicit_and_ignores_quoted_delimiters(self):
        depth = readiness.MAX_REVIEW_DEPTH
        for opening, value, closing in ((b"[", b"0", b"]"),
                                        (b'{"child":', b"null", b"}")):
            with self.subTest(opening=opening):
                accepted = opening * depth + value + closing * depth
                self.assertIsNotNone(readiness.load_json(accepted, "at depth limit"))
                rejected = opening * (depth + 1) + value + closing * (depth + 1)
                with self.assertRaisesRegex(readiness.ReadinessError, "nesting exceeds"):
                    readiness.load_json(rejected, "beyond depth limit")
        # JSON escaping must not make data look like structural nesting.
        value = {"summary": '[{"quoted": "\\\\\\\"' * (depth + 1)}
        self.assertEqual(readiness.load_json(json.dumps(value).encode(), "quoted data"), value)

    def test_json_direct_loader_enforces_byte_limit(self):
        raw = b'"' + b"x" * readiness.MAX_REVIEW_BYTES + b'"'
        with self.assertRaisesRegex(readiness.ReadinessError, "too large"):
            readiness.load_json(raw, "oversized direct input")

    def test_missing_duplicate_untracked_and_wrong_hash_evidence_fail(self):
        original = copy.deepcopy(self.record)
        reference = original["gates"][0]["evidence"][0]
        variants = [[], [reference, reference], [{"path": "untracked.json", "sha256": "a" * 64}],
                    [dict(reference, sha256="a" * 64)]]
        for refs in variants:
            with self.subTest(refs=refs):
                self.record = copy.deepcopy(original)
                self.record["gates"][0]["evidence"] = refs
                self.seal(refresh=False)
                with self.assertRaises(readiness.ReadinessError):
                    self.check()

    def test_historical_source_wrong_gate_and_software_receipts_are_not_gate_reviews(self):
        mutations = [lambda record: record.update(version="0.9.0-rc.4"),
                     lambda record: record.update(runtime_tree_sha256="a" * 64),
                     lambda record: record.update(gate="R5-G2"),
                     lambda record: record.update(status="failed"),
                     lambda record: record.update(document_type="software-validation"),
                     lambda record: record.update(waiver="No actual test required"),
                     lambda record: record.update(evidence_refs=[])]
        for change in mutations:
            with self.subTest(change=change):
                self.prepare("0.9.0-rc.5")
                self.replace_evidence(change)
                with self.assertRaises(readiness.ReadinessError):
                    self.check()

    def test_stable_and_one_zero_require_all_five_external_design_components(self):
        for version in ("0.9.0", "1.0.0"):
            with self.subTest(version=version):
                self.prepare(version)
                self.assertEqual(self.check()["stable_components"], list(readiness.STABLE_COMPONENTS))
                self.record["gates"] = self.record["gates"][:-1]
                self.seal(refresh=False)
                with self.assertRaisesRegex(readiness.ReadinessError, "exactly the reviewed gates"):
                    self.check()

    def test_missing_unknown_duplicate_failed_stable_components_fail(self):
        self.prepare("0.9.0")
        original = copy.deepcopy(self.record)
        components = original["gates"][-1]["components"]
        variants = [components[:-1], components + [components[0]],
                    components + [{"id": "waiver", "status": "passed", "evidence": []}],
                    [dict(item, status="open") if item["id"] == "physical" else item for item in components]]
        for items in variants:
            with self.subTest(components=items):
                self.record = copy.deepcopy(original)
                self.record["gates"][-1]["components"] = items
                self.seal(refresh=False)
                with self.assertRaises(readiness.ReadinessError):
                    self.check()

    def test_stable_component_cannot_reuse_software_or_other_component_evidence(self):
        self.prepare("0.9.0")
        self.record["gates"][-1]["components"][0]["evidence"] = self.record["gates"][0]["evidence"]
        self.seal(refresh=False)
        with self.assertRaisesRegex(readiness.ReadinessError, "exact source/gate"):
            self.check()
        self.prepare("0.9.0")
        components = self.record["gates"][-1]["components"]
        components[0]["evidence"] = components[1]["evidence"]
        self.seal(refresh=False)
        with self.assertRaisesRegex(readiness.ReadinessError, "exact source/gate"):
            self.check()

    def test_publisher_refuses_open_review_before_any_remote_call_or_mutation(self):
        self.record["gates"][0]["status"] = "open"
        self.seal(refresh=False)
        local, branch, client = self.product()
        with self.assertRaisesRegex(readiness.ReadinessError, "not passed"):
            publication.publish_preflighted(REPOSITORY, local, branch, True, client)
        self.assertEqual(client.events, [])
        self.assertEqual(client.commands, [])
        self.assertIsNone(client.tag)
        self.assertIsNone(client.release)

    def test_software_dry_run_is_available_with_open_review(self):
        self.record["gates"][0]["status"] = "open"
        self.record["source"]["sha256"] = None
        self.seal(refresh=False)
        local, branch, client = self.product()
        result = publication.publish_preflighted(REPOSITORY, local, branch, False, client)
        self.assertEqual(result["mode"], "dry_run")
        self.assertEqual(result["release_readiness"]["status"], "not_checked")
        self.assertTrue(result["release_readiness"]["required"])
        self.assertEqual(client.commands, [])

    def test_passed_candidate_review_allows_fake_publication_and_records_binding(self):
        local, branch, client = self.product()
        with mock.patch.object(publication, "clean_snapshot", return_value=COMMIT):
            result = publication.publish_preflighted(REPOSITORY, local, branch, True, client)
        self.assertEqual(result["action"], "published_verified")
        self.assertEqual(result["release_readiness"]["source"], self.record["source"])
        self.assertFalse(client.release["draft"])
        self.assertTrue(client.release["prerelease"])
        self.assertEqual(client.latest["tag_name"], "v0.8.2")

    def test_readiness_is_rechecked_before_draft_and_asset_mutations(self):
        local, branch, client = self.product()
        def change_after_tag(arguments):
            if arguments[:3] == ["api", "--method", "POST"]:
                self.write("README.md", "Changed input after tag creation.\n")
        client.after_command = change_after_tag
        with mock.patch.object(publication, "clean_snapshot", return_value=COMMIT):
            with self.assertRaises((readiness.ReadinessError, readiness.PackageError)):
                publication.publish_preflighted(REPOSITORY, local, branch, True, client)
        self.assertEqual(len(client.commands), 1)
        self.assertIsNone(client.release)


if __name__ == "__main__":
    unittest.main()
