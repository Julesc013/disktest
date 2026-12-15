#!/usr/bin/env python3
"""Capture actual entry/control commands and disposable managed/synthetic jobs.

No disk target, elevated install, network package acquisition, default prefix
or real profile is used. The exact candidate runtime is captured; final
packaging of the resulting gallery is separately qualified.
"""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from generate_previews_07 import replay, png_view
from build_formats import build_formats
from delivery_formats import installable, source_archive as source_project_archive, format_schema, extract_source
from capture_entry_delivery_rc5 import extracted_and_portable, managed_variants
from source_metadata import runtime_binding
from verify_route_gallery_rc5 import INPUTS, RULES, VERSION, digest, verify_observation, verify_provider_events
from verify_control_rc5 import require
from selector_gallery_cases_rc5 import PROVIDERS, REVIEW_RULES, FRAME_ANCHORS, run_signal_fixture, verify_review_events


def run_capture(destination, text_only=False):
    if os.geteuid() == 0:
        raise RuntimeError("Route gallery requires an ordinary account, not root")
    destination = Path(destination).resolve()
    destination.mkdir(parents=True, exist_ok=True)
    before = runtime_binding(ROOT)
    inputs = {name: digest((ROOT/name).read_bytes()) for name in INPUTS}
    cases = []
    with tempfile.TemporaryDirectory(prefix="disktest-route-gallery-") as temporary:
        root = Path(temporary)
        home = root/"home"; home.mkdir(mode=0o700)
        env = {"PATH": os.defpath, "HOME": str(home), "XDG_STATE_HOME": str(root/"state"),
               "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8", "TERM": "dumb",
               "PYTHONDONTWRITEBYTECODE": "1", "PIP_NO_INDEX": "1", "PIP_DISABLE_PIP_VERSION_CHECK": "1"}
        base = [sys.executable, "-I", "-S", "-B", str(ROOT/"run.py")]
        no = ["--no-log", "--color", "never"]
        def run(args, *, timeout=90, extra_env=None, stdin_data=None):
            return subprocess.run([str(x) for x in args], **({"stdin":subprocess.DEVNULL} if stdin_data is None else {"input":stdin_data}),
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=str(root), env={**env, **(extra_env or {})}, timeout=timeout)
        def execute(name, args, *, extra_env=None, stdin_data=None, event_path=None,
                    signal_mode=None, ready=None, frame_anchors=()):
            print("Capturing " + name, flush=True)
            p = (run_signal_fixture(args, cwd=root, env={**env, **(extra_env or {})}, ready=ready, mode=signal_mode)
                 if signal_mode else run(args, extra_env=extra_env, stdin_data=stdin_data))
            try:
                raw = verify_observation(name, p.returncode, p.stdout, p.stderr)
            except Exception:
                (destination / (name + ".failed.stdout")).write_bytes(p.stdout)
                (destination / (name + ".failed.stderr")).write_bytes(p.stderr)
                (destination / (name + ".failed.exit.txt")).write_text(str(p.returncode) + "\n")
                raise
            row = {"name": name, "scope": RULES[name][0], "command": [str(x) for x in args],
                   "exit_status": p.returncode, "files": [], "images": []}
            def keep(filename, data):
                (destination/filename).write_bytes(data)
                row["files"].append({"file": filename, "bytes": len(data), "sha256": digest(data)})
            for suffix, data in ((".stdout", p.stdout), (".stderr", p.stderr), (".ansi.txt", raw)):
                keep(name+suffix, data)
            if event_path is not None:
                event_bytes = event_path.read_bytes()
                if RULES[name][0] == "fixture-discovery":
                    verify_review_events(name, [json.loads(line) for line in event_bytes.splitlines()], require)
                else:
                    verify_provider_events(name, event_bytes)
                keep(name+".events.jsonl", event_bytes)
            offsets = [("result", len(raw))]
            # Retain the beginning of long actual documents/installer previews,
            # then the exact end; do not fabricate a summary in the terminal.
            lines = raw.splitlines(keepends=True)
            if len(lines) > 38:
                offsets.insert(0, ("opening", sum(len(line) for line in lines[:10])))
            if name == "doctor-json":
                for key in ("operation_authorization", "target_accessed"):
                    matches = [i for i,line in enumerate(lines) if ('"' + key + '"').encode() in line]
                    if len(matches) != 1:
                        raise RuntimeError("Missing unique JSON safety fact " + key)
                    offsets.append((key.replace("_", "-"), sum(len(line) for line in lines[:matches[0]+1])))
            if name == "inventory-selector":
                for label, anchor in (("page-two",b"2/2"),("hidden-row",b"Choose a row number"),
                                      ("no-matches",b"No matching list entries"),("fresh-row",b"FIXTURE-SERIAL-03-2")):
                    position = raw.index(anchor)
                    end = raw.index(b"Device:",position) + len(b"Device:")
                    offsets.append((label,end))
            for label, anchor in FRAME_ANCHORS.get(name, ()):
                position = raw.index(anchor) + len(anchor)
                line_end = raw.find(b"\n", position)
                offsets.append((label, len(raw) if line_end == -1 else line_end + 1))
            for label, anchor in frame_anchors:
                position = raw.index(anchor)
                end = raw.find(b"\n", position)
                offsets.append((label,len(raw) if end==-1 else end+1))
            for label, end in offsets:
                screen = replay(raw, 100, 42, [], end=end)
                viewport_name = name+"-"+label+".viewport.txt"
                text = ["".join(cell[0] for cell in line[:screen.columns]) for line in screen.lines[-screen.rows:]]
                viewport = ("\n".join(text + [""]*(screen.rows-len(text)))+"\n").encode()
                keep(viewport_name, viewport)
                frame = {"file": viewport_name, "source_end_byte": end, "source_sha256": digest(raw),
                         "viewport_sha256": digest(viewport), "columns": 100, "rows": 42}
                if not text_only:
                    png = png_view(screen, name+" / "+label, "ACTUAL PROCESS / "+RULES[name][0].upper())
                    image_name = name+"-"+label+".png"
                    import io
                    buffer = io.BytesIO(); png.save(buffer, "PNG", optimize=True)
                    keep(image_name, buffer.getvalue())
                    frame.update(file=image_name, pixel_width=png.width, pixel_height=png.height)
                row["images"].append(frame)
            cases.append(row)
            return p
        execute("source-help", base+["--help"])
        execute("source-version", base+["--version"])
        execute("source-noargs",base)
        incomplete = root/"incomplete"; incomplete.mkdir()
        shutil.copyfile(ROOT/"run.py", incomplete/"run.py")
        execute("source-incomplete", base[:-1]+[incomplete/"run.py", "--version"])
        execute("doctor-human", base+["doctor"]+no)
        execute("doctor-json", base+["doctor", "--json"]+no)
        execute("doctor-json-error", base+["doctor", "--json", "--output", "debug", "--no-log"])
        entry_fixture = ROOT/"tools/capture_entry_fixture_rc5.py"
        guard_fixture = root / "ordinary-review-guard"
        guard_fixture.mkdir(mode=0o700)
        execute("source-unprivileged-start", base[:-1]+[entry_fixture, "review-without-elevation", guard_fixture])
        for mode in ("human","json"):
            selected = root/("controlled-doctor-"+mode); selected.mkdir(mode=0o700)
            execute("doctor-controlled-"+mode, base[:-1]+[entry_fixture,"doctor-"+mode,selected],
                    frame_anchors=(("tools", b"not installed"),) if mode=="human" else ())
        execute("config-show", base+["config", "show"]+no)
        # RC10 templates preserve explicit choices only. Round-trip an
        # actual queue setting and reset all four paths to account defaults.
        profile = ["--read-depth", "8", "--operator-log-dir", "", "--internal-debug-dir", "",
                   "--recovery-state-dir", "", "--qualification-report-dir", ""] if VERSION in ("0.9.0-rc.10", "0.9.0-rc.11", "0.9.0-rc.12") else []
        template = execute("config-template", base+["config", "template", "--no-log"]+profile)
        pref = root/"preferences.json"; pref.write_bytes(template.stdout)
        execute("config-valid", base+["config", "validate", "--preferences-file", pref]+no)
        invalid = root/"invalid.json"; invalid.write_text('{"schema_version":2,"preferences":{"read_depth":-1}}\n')
        execute("config-invalid", base+["config", "validate", "--preferences-file", invalid]+no)
        execute("catalog", base+["catalog"]+no)
        for name in ("inspect", "plan"):
            execute(name, base+[name, "--simulate", "sata-ssd"]+no)
        for mode in ("adaptive","native-auto","custom","stock","kernel","fallback","timeout","none","selector","mounted-hold"):
            event_path = root/(mode+".events.jsonl")
            execute("inventory-"+mode, base[:-1]+[ROOT/"tools/capture_inventory_fixture_rc5.py", mode,
                "--events", event_path],
                stdin_data=b"next\n1\nprev\nfilter NOMATCH\nlist\nrefresh\n2\n" if mode=="selector" else None,
                event_path=event_path)
        for mode in PROVIDERS:
            event_path = root/(mode+".events.jsonl")
            args = base[:-1]+[ROOT/"tools/capture_inventory_fixture_rc5.py", mode, "--events", event_path]
            ready = root/(mode+".ready") if mode.startswith(("pause-", "stock-pause-")) else None
            if ready is not None:
                args += ["--ready", ready]
            execute("inventory-"+mode, args, stdin_data=b"1\n" if mode=="adaptive-select" else None,
                    event_path=event_path, signal_mode=mode if ready is not None else None, ready=ready)
        for name in REVIEW_RULES:
            mode = name[len("review-"):]
            event_path = root/(mode+".events.jsonl")
            execute(name, base[:-1]+[ROOT/"tools/capture_selector_fixture_rc5.py", mode, "--events", event_path],
                    stdin_data=b"\n/dev/disk/by-id/FIXTURE-SNA\n" if mode.startswith("stable-") else
                    b"1\nyes\n\n/dev/fixture-invalid\nyes\nsdz\nno\nq\nyes\n" if mode=="stale-retry" else
                    b"1\nyes\n\nyes\nchange\n/dev/sdy\nyes\n\nyes\nno\nyes\n" if mode=="change-target" else None,
                    event_path=event_path)
        # Build from the committed clean input, not from an unrelated cached artifact.
        formats = build_formats(ROOT, root/"formats", VERSION)
        # The installer must actually accept its complete delivered source ZIP,
        # not only a checkout directory; full gallery growth is part of this
        # explicit delivery boundary.
        source_archive = root/"formats"/installable(formats)
        relocated = root/"relocated space"; relocated.mkdir()
        pyz = relocated/("candidate.pyz")
        shutil.copyfile(root/"formats"/formats["formats"]["pyz"], pyz)
        portable = base[:-1]+[pyz]
        execute("pyz-help", portable+["--help"])
        execute("pyz-relocated-version", portable+["--version"])
        extracted_and_portable(execute,root,base,source_archive,portable)
        delivered_events = root/"portable-inventory.events.jsonl"
        execute("inventory-delivered-pyz", base[:-1]+[ROOT/"tools/capture_delivered_inventory_fixture_rc5.py", pyz,
            "--events", delivered_events], event_path=delivered_events, signal_mode="delivered-pyz")
        delivery_witness = next(json.loads(line)["payload"] for line in delivered_events.read_text().splitlines()
                                if json.loads(line)["kind"] == "fixture.delivery.archive")
        require(delivery_witness["archive_sha256"] == digest(pyz.read_bytes()) and
                delivery_witness["build_commit"] == formats["commit"] and
                delivery_witness["runtime_tree_sha256"] == formats["runtime_tree_sha256"],
                "Delivered selector did not exercise the built exact portable archive")
        bad_pyz = root/"incomplete.pyz"
        with zipfile.ZipFile(bad_pyz, "w") as archive:
            archive.writestr("__main__.py", (ROOT/"run.py").read_bytes())
        execute("pyz-incomplete", base[:-1]+[bad_pyz, "--version"])
        pyz.chmod(0o700)
        empty_path = root/"no-interpreter"; empty_path.mkdir()
        execute("pyz-missing-interpreter", [pyz, "--version"], extra_env={"PATH":str(empty_path)})

        old = root/"rc4"; old.mkdir()
        # Extract the explicitly named historical trusted repository paths.
        archive = subprocess.run(["git", "-C", str(ROOT), "archive", "v0.9.0-rc.4", "--",
            "disktest.py", "disktest_core", "install.py", "tools/disktest_launcher.py",
            "disktest_build.py", "pyproject.toml", "README.md"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True, timeout=30).stdout
        subprocess.run(["tar", "-x", "-C", str(old)], input=archive, check=True, timeout=30)
        prefix = root/"owned prefix"; entry = prefix/"bin/disktest"
        def manage(tool, action, *tail):
            return [sys.executable, "-I", "-S", "-B", tool, action, "--scope", "user",
                    "--prefix", prefix, "--interpreter", sys.executable, *tail]
        def install(tool, source, apply):
            selected = ("--expected-sha256", formats["files"][source.name]["sha256"]) if source == source_archive else ()
            return manage(tool, "install", "--source", source, *selected, "--native-inventory", "--no-inventory",
                          "--disktest-shell", "none", *(["--apply"] if apply else []))
        installer = ROOT/"install.py"
        execute("managed-rc4-preview", install(old/"install.py", old, False))
        if prefix.exists(): raise RuntimeError("Preview created an installation")
        execute("managed-rc4-install", install(old/"install.py", old, True))
        marker = prefix/"unrelated.txt"; marker.write_bytes(b"operator data stays\n")
        upgraded = execute("managed-upgrade", install(installer, source_archive, True))
        txn = re.search(rb"Recovery/rollback transaction: ([^\s]+)", upgraded.stdout).group(1).decode()
        execute("managed-status", manage(installer, "status"))
        execute("managed-version", [entry, "--version"])
        execute("managed-help",[entry,"--help"])
        execute("managed-noargs",[entry])
        execute("managed-repeat", install(installer, source_archive, True))
        execute("managed-rollback-preview", manage(installer, "rollback", "--transaction", txn))
        execute("managed-rollback", manage(installer, "rollback", "--transaction", txn, "--apply"))
        execute("managed-old-version", [entry, "--version"])
        execute("managed-reinstall", install(installer, source_archive, True))
        if VERSION in ("0.9.0-rc.10", "0.9.0-rc.11", "0.9.0-rc.12"):
            # Actual independently encoded synthetic correction, not a mock
            # screenshot; keep specific material transitions as true prefixes.
            execute("rc10-correction-witness", base[:-1]+[ROOT/"tools/capture_rc10_correction.py"],
                    frame_anchors=(("review", b"three exact reads are required."),
                                   ("correcting", b"write not yet verified"),
                                   ("verified", b"original incident retained")))
            manager = prefix / "bin/disktest-manage"
            selected = ["--source", source_archive, "--expected-sha256", formats["files"][source_archive.name]["sha256"]]
            exact_entry = entry.read_bytes()
            execute("managed-rc10-reinstall-preview", [manager, "reinstall", *selected])
            execute("managed-rc10-reinstall", [manager, "reinstall", *selected, "--apply"])
            require(entry.read_bytes() == exact_entry, "Explicit reinstall did not retain the selected entry")
            # The missing entry is created only inside this isolated disposable
            # installation. Neither real default prefix nor user data is touched.
            entry.unlink()
            execute("managed-rc10-repair-preview", [manager, "repair", *selected])
            require(not entry.exists(), "Repair preview materialized the entry")
            execute("managed-rc10-repair", [manager, "repair", *selected, "--apply"])
            require(entry.read_bytes() == exact_entry, "Repair did not restore the exact owned entry")
            execute("managed-rc10-reset-preview", [manager, "reset"])
            execute("managed-rc10-reset", [manager, "reset", "--apply"])
            state = root / "current-job-state"; debug = root / "current-job-debug"
            state.mkdir(mode=0o700); debug.mkdir(mode=0o700)
            execute("managed-rc10-job-cancel", [entry, "--simulate", "cancel", "--yes", "--job-checked", "--allow-destructive",
                    "--no-preferences", "--no-log", "--inventory", "none", "--color", "never", "--progress", "plain",
                    "--internal-debug-dir", debug, "--recovery-state-dir", state])
            job, = state.glob("*.job.jsonl")
            before_job = digest(job.read_bytes())
            execute("managed-rc10-job-inspect", [entry, "job", "inspect", job, "--no-log", "--no-preferences",
                                                  "--internal-debug-dir", debug, "--color", "never"])
            require(digest(job.read_bytes()) == before_job and marker.read_bytes() == b"operator data stays\n",
                    "Inspection or maintenance changed a retained job or unrelated data")
        execute("managed-recovery-preview", manage(installer, "recover"))
        execute("managed-uninstall-preview", manage(installer, "uninstall"))
        if not entry.is_file(): raise RuntimeError("Uninstall preview changed entrypoint")
        execute("managed-uninstall", manage(installer, "uninstall", "--apply"))
        execute("managed-uninstalled-status", manage(installer, "status"))
        if entry.exists() or marker.read_bytes() != b"operator data stays\n":
            raise RuntimeError("Uninstall failed or affected unrelated file")
        execute("installer-invalid-prefix", [sys.executable, "-I", "-S", installer, "install", "--scope", "custom"])
        bashrc,zshrc = home/".bashrc",home/".zshrc"
        sentinel=b"# unrelated fixture profile line\n"
        bashrc.write_bytes(sentinel); zshrc.write_bytes(sentinel)
        shell_flags=("--bashrc",bashrc,"--zshrc",zshrc)
        execute("managed-shell-install", manage(installer,"install","--source",source_archive,
            "--expected-sha256", formats["files"][source_archive.name]["sha256"], "--native-inventory","--no-inventory",
            "--disktest-shell","both",*shell_flags,"--apply"))
        execute("managed-bash-version", ["/bin/bash","--noprofile","--norc","-c",
            '. "$1"; disktest --version',"fixture",bashrc])
        execute("managed-zsh-version", ["/usr/bin/zsh","-f","-c",
            '. "$1"; disktest --version',"fixture",zshrc])
        execute("managed-shell-status", manage(installer,"status","--product","both"))
        execute("managed-shell-uninstall",manage(installer,"uninstall",*shell_flags,"--apply"))
        if bashrc.read_bytes()!=sentinel or zshrc.read_bytes()!=sentinel or entry.exists():
            raise RuntimeError("Shell uninstall failed to retain unrelated profile content")

        managed_variants(execute,run,root,installer,source_archive,old,entry_fixture,ROOT/"releases/alsblk/2.0.0/lsblk-auto-2.0.zip")
        venv = root/"venv"
        p = run([sys.executable, "-m", "venv", venv], timeout=120)
        if p.returncode:
            raise RuntimeError("Disposable venv prerequisite failed: " + p.stderr.decode("utf-8", "replace"))
        pip = [venv/"bin/python", "-m", "pip", "--disable-pip-version-check"]
        wheel = root/"formats"/formats["formats"]["wheel"]
        sdist = root/"formats"/source_project_archive(formats)
        if format_schema(VERSION) == 2:
            sdist = extract_source(sdist, root / "source-project", VERSION)
        old_build = root/"old-wheel"; old_build.mkdir()
        built = run([sys.executable, "-I", "-S", "-B", "-c",
            "import sys; sys.path.insert(0,sys.argv[1]); import disktest_build; print(disktest_build.build_wheel(sys.argv[2]))",
            old, old_build])
        if built.returncode: raise RuntimeError("Immutable RC4 wheel build failed: " + built.stderr.decode())
        old_wheel = old_build / built.stdout.decode().strip()
        execute("wheel-rc4-install", pip+["install","--no-index","--no-deps",old_wheel])
        execute("wheel-rc4-version", [venv/"bin/disktest", "--version"])
        execute("wheel-install", pip+["install","--no-index","--no-deps",wheel])
        detached_bin = root/"without-venv"; detached_bin.mkdir()
        shutil.copyfile(venv/"bin/disktest", detached_bin/"disktest")
        (detached_bin/"disktest").chmod(0o700)
        execute("wheel-missing-venv", [detached_bin/"disktest", "--version"])

        execute("wheel-help", [venv/"bin/disktest", "--help"])
        execute("wheel-version", [venv/"bin/disktest", "--version"])
        execute("wheel-noargs",[venv/"bin/disktest"])
        execute("wheel-downgrade", pip+["install","--no-index","--no-deps",old_wheel])
        execute("wheel-downgraded-version", [venv/"bin/disktest", "--version"])
        execute("wheel-reupgrade", pip+["install","--no-index","--no-deps",wheel])
        execute("wheel-uninstall", pip+["uninstall","-y","disktest"])
        if (venv/"bin/disktest").exists(): raise RuntimeError("Wheel uninstall retained entry")
        execute("sdist-install", pip+["install","--no-index","--no-deps","--no-build-isolation",sdist])
        execute("sdist-version", [venv/"bin/disktest", "--version"])
        execute("sdist-help",[venv/"bin/disktest","--help"])
        execute("sdist-noargs",[venv/"bin/disktest"])
        execute("sdist-uninstall", pip+["uninstall","-y","disktest"])
        if (venv/"bin/disktest").exists(): raise RuntimeError("Sdist uninstall retained entry")
        if set(RULES) != {r["name"] for r in cases}: raise RuntimeError("Incomplete route catalogue")
        manifest = {"schema": 2 if text_only else 1, "version": VERSION, **before, "generator_inputs": inputs,
            "captured_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "ordinary_account": True, "physical_target_operations": 0, "source_commit": formats["commit"],
            "build_runtime_tree_sha256": formats["runtime_tree_sha256"],
            "installable_sha256": formats["files"][source_archive.name]["sha256"],
            "managed_checks":{"operator_file_preserved":True,"preview_no_prefix":True,"fresh_uninstalled_status":True,"shell_profiles_preserved":True},
            "cases": cases}
    if before != runtime_binding(ROOT) or inputs != {name: digest((ROOT/name).read_bytes()) for name in INPUTS}:
        raise RuntimeError("Source/generator changed during capture")
    (destination/"route-manifest.json").write_text(json.dumps(manifest, indent=2)+"\n")
    print("Captured %d actual entry, control, install and synthetic routes" % len(cases))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--text-only", action="store_true", help="Retain actual terminal text instead of rendering images")
    args = parser.parse_args()
    run_capture(args.output, args.text_only)
