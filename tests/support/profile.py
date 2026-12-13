"""Shared profile fixtures. Test cases own the expected outcomes."""
import importlib.util
from pathlib import Path
import unittest


from support.paths import ROOT

SPEC = importlib.util.spec_from_file_location("profile_release083", ROOT / "tools/profile_release083.py")

profile = importlib.util.module_from_spec(SPEC)

SPEC.loader.exec_module(profile)

class ProfileFixture(unittest.TestCase):

    def fake_baseline(self, version="0.8.5"):
        files = {"disktest.py": ('VERSION = %r\n' % version).encode()}
        return {"commit": "a" * 40, "version": version, "files": files,
                "binding": profile.runtime_binding_from_hashes({k: profile.digest(v) for k, v in files.items()})}

    def fake_measure(self, argv, timeout, cwd):
        scenario = argv[argv.index("--simulate") + 1]
        case = next(item for item in profile.CASES if item["scenario"] == scenario and
                    item["plan_only"] == ("--plan-only" in argv))
        required = case.get("baseline_required", case["required"]) if Path(argv[4]).parent.name == "baseline" else case["required"]
        stdout = "SYNTHETIC " + " ".join(required)
        row = {"actual_exit": case["exit"], "timed_out": False, "output_complete": True,
               "wall_seconds": .75, "user_cpu_seconds": .25, "system_cpu_seconds": .25,
               "cpu_seconds": .5, "peak_rss_kib": 512,
               "collector_rss_kib_before_launch": 256,
               "stdout_bytes": len(stdout.encode()), "stderr_bytes": 0,
               "stdout_sha256": profile.digest(stdout.encode()), "stderr_sha256": profile.digest(b"")}
        return row, stdout, ""
