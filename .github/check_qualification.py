"""The dev Verify lane should collect independent evidence after a UI failure.

These checks review the actual workflow conditions. They do not claim a hosted
job ran, permit publication with failed checks, or touch a device.
"""
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class IndependentDevelopmentEvidence(unittest.TestCase):
    def test_each_application_lane_retains_a_distinct_strict_receipt(self):
        workflow = (Path(__file__).resolve().parent/"workflows/workshop.yml").read_text()
        app = workflow.split("  offline:\n",1)[1].split("\n  linux-userspace:",1)[0]
        self.assertIn("python -IB tests/run_suite_08.py --application --verbose",app)
        self.assertIn('--report-json "$RUNNER_TEMP/application-${{ matrix.python }}.json"',app)
        self.assertIn('--expected-python "${{ matrix.reported }}"',app)
        self.assertIn("name: application-${{ matrix.python }}",app)
        self.assertIn("path: ${{ runner.temp }}/application-${{ matrix.python }}.json",app)
        self.assertIn("if-no-files-found: error",app)
        self.assertNotIn("continue-on-error",app.split("id: application_suite",1)[-1])
        self.assertIn("Archived controller regression witnesses only",workflow)

    def test_every_interpreter_runs_the_current_cli_and_retains_its_inputs(self):
        workflow = (Path(__file__).resolve().parent/"workflows/workshop.yml").read_text()
        job = workflow.split("  offline:\n",1)[1].split("  linux-userspace:",1)[0]
        self.assertIn("tools/qualify_application_cli.py",job)
        cli = job.split("id: application_cli",1)[1].split("      - name:",1)[0]
        self.assertIn("!cancelled()",cli)
        self.assertNotIn("steps.application_suite",cli)
        self.assertIn('--expected-python "${{ matrix.reported }}"',cli)
        self.assertIn("name: application-cli-${{ matrix.python }}",cli)
        self.assertIn("if-no-files-found: error",cli)
        self.assertIn("--pattern 'application-cli-3.*'",workflow)
        self.assertNotIn("--simulate",job)

    def test_delivery_does_not_share_the_application_deadline(self):
        workflow = (Path(__file__).resolve().parent/"workflows/workshop.yml").read_text()
        offline = workflow.split("  offline:\n", 1)[1].split("\n  linux-userspace:", 1)[0]
        self.assertIn("  delivery:\n", workflow)
        delivery = workflow.split("  delivery:\n", 1)[1].split("\n  matrix-check:", 1)[0]
        self.assertIn("    needs: lanes\n", delivery)
        self.assertIn("python-version: ${{ needs.lanes.outputs.delivery_python }}", delivery)
        self.assertIn("delivery_python: ${{ steps.catalog.outputs.delivery_python }}", workflow)
        self.assertIn("fetch-depth: 0", delivery)
        self.assertIn("bash .github/ubuntu_packages.sh delivery", delivery)
        for required in ("python -IB tests/engine/measure_published.py", "name: delivery-controls",
                         "python -B -m tests.engine.measure_install"):
            self.assertIn(required, delivery)
            self.assertNotIn(required, offline)
            self.assertEqual(workflow.count(required), 1)
        self.assertIn("if-no-files-found: error", delivery)
        self.assertNotIn("continue-on-error", delivery)
        self.assertNotIn("matrix.python", delivery)
        self.assertNotIn("steps.application_suite", delivery)

    def test_delivery_interpreter_comes_from_the_reviewed_matrix(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "catalog"
            subprocess.run([sys.executable, "-B", "tools/validation_lanes.py",
                            "--github-output", str(output)], cwd=root, check=True)
            catalog = dict(line.split("=", 1) for line in output.read_text().splitlines())
        profiles = json.loads(catalog["python"])["include"]
        selected, = (p for p in profiles if p["python"] == "3.12")
        self.assertFalse(selected["preview"])
        self.assertEqual(catalog.get("delivery_python"), selected["version"])

    def test_offline_matrix_requires_all_four_producers_and_a_clean_rebuild(self):
        workflow = (Path(__file__).resolve().parent/"workflows/workshop.yml").read_text()
        self.assertIn("  matrix-check:",workflow)
        job = workflow.split("  matrix-check:",1)[1].split("\n  history:",1)[0]
        self.assertIn("needs: [offline, linux-userspace, transfer-controls, delivery]",job)
        self.assertIn("--pattern 'transfer-controls'",job)
        self.assertIn("--pattern 'delivery-controls'",job)
        self.assertIn("name: delivery-controls",workflow)
        self.assertIn('gh run download "$GITHUB_RUN_ID"',job)
        self.assertIn("tools/check_application_matrix.py",job)
        self.assertNotIn("continue-on-error",job)
        self.assertNotIn("contents: write",workflow)

    def test_publication_also_requires_current_application_and_supplied_archive_rehearsal(self):
        workflows = Path(__file__).resolve().parent/"workflows"
        application = (workflows/"workshop.yml").read_text()
        candidate = (workflows/"candidate.yml").read_text()
        self.assertIn("  workflow_call:\n", application)
        self.assertIn("  application:\n", candidate)
        job = candidate.split("  application:\n",1)[1].split("\n  publish:",1)[0]
        self.assertIn("uses: ./.github/workflows/workshop.yml", job)
        self.assertNotIn("continue-on-error", job)
        self.assertIn("  publish:\n    needs: application\n", candidate)
        self.assertNotIn("workflows/ci.yml", candidate)
        self.assertNotIn("--publish",application)
        self.assertNotIn("contents: write",application)
        self.assertIn("uses: ./.github/workflows/guest.yml",application)
        self.assertIn("needs: [matrix-check, guest, journey]",application)
        self.assertIn("tools/release_readiness.py --fingerprint",application)
        self.assertIn("tools/release_readiness.py --check",candidate)
        self.assertIn("tools/qualify_candidate.py",application)
        self.assertIn("tools/qualify_candidate.py",candidate)
        self.assertIn("tools/check_public_markdown.py", application)
        self.assertIn("tests.engine.measure_held_terminals",application)
        self.assertIn("tools/test_qualification.py",application)
        for text in (application,candidate):
            for artifact in ("offline-matrix","guest-*","operator-journeys"):
                self.assertIn(artifact,text)
        self.assertIn("python -IB tests/engine/measure_published.py", application)
        self.assertIn("tools/check_application_matrix.py", application)
        verify = candidate.split("  verify-publication:\n", 1)[1]
        self.assertLess(verify.index("bash .github/ubuntu_packages.sh delivery"),
                        verify.index("tools/verify_published_release.py"))
        self.assertIn("command -v zsh", verify)

    def test_whole_file_controls_are_a_required_independent_job(self):
        workflow = (Path(__file__).resolve().parent/"workflows/workshop.yml").read_text()
        self.assertIn("  transfer-controls:\n",workflow)
        controls = workflow.split("  transfer-controls:\n",1)[1].split("\n  offline:",1)[0]
        self.assertIn("bash .github/ubuntu_packages.sh native",controls)
        self.assertIn("python3 -IB tests/engine/measure_streams.py --large",controls)
        self.assertIn("tests.engine.measure_requests --large",controls)
        self.assertIn("tests.engine.measure_repair --large",controls)
        self.assertIn("tests.engine.measure_capacity --all",controls)
        self.assertIn("tests.engine.measure_sparse --large",controls)
        self.assertIn("requests.jsonl repair.jsonl capacity.jsonl sparse.jsonl > SHA256SUMS",controls)
        self.assertIn("if-no-files-found: error",controls)
        self.assertNotIn("continue-on-error",controls)
        self.assertNotIn("||",controls)

    def test_independent_native_and_delivery_checks_require_setup_not_ui_success(self):
        workflow = (Path(__file__).resolve().parents[1] / ".github/workflows/ci.yml").read_text()
        for name, prerequisites in (
            ("Native commands on disposable regular files", ("native_tools", "offline_suite")),
            ("Profile software workflows against the immutable previous release", ("native_tools", "offline_suite")),
            ("Verify reproducible historical source archives", ("source_encoder", "offline_suite")),
            ("Verify public source and packaged CLI", ("offline_suite",)),
            ("Build reproducible release package", ("source_encoder", "offline_suite")),
            ("Qualify an isolated administrator-owned managed lifecycle", ("native_tools", "offline_suite", "release_package")),
            ("Verify the extracted release package", ("offline_suite", "release_package")),
        ):
            with self.subTest(name=name):
                step = re.search(r"(?ms)^      - name: " + re.escape(name) +
                                 r"\n(.*?)(?=^      - |\Z)", workflow).group(1)
                condition = re.search(r"(?m)^        if: (.*)$", step)
                self.assertIsNotNone(condition, "independent evidence needs explicit admission")
                self.assertIn("!cancelled()", condition.group(1))
                for dependency in prerequisites:
                    self.assertIn("steps." + dependency + ".outcome == 'success'", condition.group(1))
                    self.assertEqual(workflow.count("        id: " + dependency + "\n"), 1)
                self.assertNotIn("continue-on-error", step)
                self.assertNotIn(" || ", condition.group(1))
                self.assertNotIn("always()", condition.group(1))
                if name.startswith(("Native", "Profile", "Verify reproducible", "Qualify an")):
                    self.assertIn("matrix.python == '3.12'", condition.group(1))
        self.assertIn("needs: [offline, linux-userspace]", workflow)  # final assembly is still dependent

    def test_distribution_packages_do_not_consult_unrelated_runner_feeds(self):
        root = Path(__file__).resolve().parents[1]
        for name, roles in (("ci.yml", ["native", "encoder", "encoder", "rescue", "encoder"]),
                            ("candidate.yml", ["delivery", "delivery"]), ("release.yml", ["encoder"])):
            with self.subTest(workflow=name):
                workflow = (root / ".github/workflows" / name).read_text()
                self.assertEqual(re.findall(r"bash \.github/ubuntu_packages\.sh ([a-z]+)", workflow), roles)
                self.assertNotIn("apt-get", workflow)
        fallback = (root / "tools/provision_python.sh").read_text()
        self.assertIn("ubuntu_packages.sh", fallback)
        self.assertNotIn("apt-get", fallback)
        helper = root / ".github/ubuntu_packages.sh"
        self.assertTrue(helper.is_file(), "Missing isolated distribution package setup")
        # The test runs only a shell recorder with an empty executable search
        # path, in a temporary imitation of the runner's source directory.
        script = helper.read_text()
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp) / "sources.list.d"
            directory.mkdir()
            foreign = directory / "unrelated.list"
            foreign.write_text("unavailable repository")
            ubuntu = directory / "ubuntu.sources"
            source = Path(tmp) / "sources.list"
            script = script.replace("/etc/apt/", tmp + "/")

            def record(role, fail=False):
                stub = 'sudo() { echo "$@"; if [[ "$*" == *update* ]]; then return %d; fi; }' % (100 if fail else 0)
                return subprocess.run(["/bin/bash", "-s", "--", role], input=stub + "\n" + script,
                                      env={"PATH": tmp}, text=True, capture_output=True, cwd=tmp)

            self.assertNotEqual(record("native").returncode, 0)
            for profile in (source, ubuntu):
                profile.write_text("distribution sources")
                for role, packages in (("encoder", "zstd"), ("delivery", "zstd zsh"), ("native", "fio e2fsprogs util-linux zsh"),
                                       ("rescue", "xorriso squashfs-tools"), ("python38", "build-essential")):
                    with self.subTest(role=role, profile=profile.name):
                        result = record(role)
                        self.assertEqual(result.returncode, 0, result.stderr)
                        lines = result.stdout.splitlines()
                        self.assertEqual(len(lines), 2)
                        self.assertIn("update", lines[0])
                        self.assertIn("install", lines[1])
                        self.assertIn(packages, lines[1])
                        for command in lines:
                            self.assertIn("Dir::Etc::sourcelist=" + str(profile), command)
                            self.assertIn("Dir::Etc::sourceparts=-", command)
                            self.assertNotRegex(command.lower(), "allow-unauthenticated|insecure|trusted=yes")
                            self.assertNotIn(str(foreign), command)
            failed = record("native", fail=True)
            self.assertEqual(failed.returncode, 100)
            self.assertNotIn("install", failed.stdout)
            self.assertNotEqual(record("unknown").returncode, 0)
            self.assertEqual(foreign.read_text(), "unavailable repository")


if __name__ == "__main__":
    unittest.main()
