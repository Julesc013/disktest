#!/usr/bin/env python3
"""Capture the real startup UI on synthetic hardware, then decline Start.

Run from the repository: python3 tools/capture_startup.py
Development dependency: Pillow and DejaVu Sans Mono fonts. Runtime DiskTest
remains standard-library only. Reuses the retained PTY recorder/cell renderer;
no terminal body text is drawn or supplied by this helper.
"""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
import generate_previews_07 as capture  # noqa: E402


class StartupAnswers(capture.WizardAnswers):
    def __call__(self, prompt):
        if prompt.startswith("Start this procedure"):
            self.approvals += 1
            return "settings" if self.approvals == 1 else "no"
        if prompt.startswith("Setting"):
            self.settings += 1
            return ""  # Verify the actual Enter/default return path.
        return super().__call__(prompt)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "docs" / "images")
    args = parser.parse_args()
    destination = args.output.resolve()
    destination.mkdir(parents=True, exist_ok=True)
    source = ROOT / "disktest.py"
    before = digest(source)
    capture.ROWS = 24
    capture.WizardAnswers = StartupAnswers
    runtime = capture.load_runtime()
    manifest = {
        "program_version": runtime.VERSION,
        "captured_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "source_sha256": before,
        "hardware": "synthetic fixtures; no real disk commands or workload",
        "method": "Actual PTY bytes replayed by the retained terminal-cell renderer",
        "reproduce": "python3 tools/capture_startup.py",
        "generator_inputs": {name: digest(ROOT / name) for name in (
            "tools/capture_startup.py", "tests/generate_previews_07.py",
            "tests/generate_previews_06.py", "tests/generate_mock_buffers.py")},
        "cases": [],
    }
    with tempfile.TemporaryDirectory(prefix="disktest-startup-") as temporary:
        for width in (80, 40):
            capture.DEST = Path(temporary) / str(width)
            capture.DEST.mkdir()
            result = capture.capture_case("wizard", ("sata-hdd", True,
                ("--output", "readable", "--no-log"), width, "xterm-256color"), runtime)
            if result["exit_status"] != 130:
                raise RuntimeError("Startup capture must decline Start, not execute a workload")
            raw = (capture.DEST / "wizard.ansi.txt").read_bytes()
            selected = {"wizard_settings.png": "settings-%sx24.png" % width}
            if width == 80:
                order_heading = raw.find(b"Work-order check")
                if order_heading < 0:
                    raise RuntimeError("The capture is missing the work-order boundary")
                plan_end = raw.rfind(b"\n", 0, order_heading) + 1
                capture.save_frame("full_plan", raw, plan_end, width, [],
                                   "Procedure / before work-order confirmation")
                selected["full_plan.png"] = "plan-80x24.png"
                prompt = next(p for p in result["prompts"]
                              if p["prompt"].startswith("Are all these work-order"))
                capture.save_frame("work_order", raw, prompt["byte_offset"], width,
                                   [], "Work-order confirmation / default unsure")
                selected["work_order.png"] = "work-order-80x24.png"
            case = {"columns": width, "rows": 24, "exit_status": 130,
                    "command": result["command"], "prompts": result["prompts"], "files": []}
            selected["wizard.ansi.txt"] = "startup-%sx24.ansi.txt" % width
            for filename, published in selected.items():
                output = destination / published
                shutil.copyfile(capture.DEST / filename, output)
                case["files"].append({"file": published, "sha256": digest(output),
                                      "bytes": output.stat().st_size})
            manifest["cases"].append(case)
    if digest(source) != before:
        raise RuntimeError("Runtime changed during capture; regenerate previews")
    (destination / "startup-manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print("Captured four startup previews and two raw PTY transcripts in " + str(destination))


if __name__ == "__main__":
    main()
