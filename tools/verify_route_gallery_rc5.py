"""Verify captured non-workload routes from exact actual process streams."""
import base64
import hashlib
import json
import re
from pathlib import Path

from qualify_linux import verified_chunk
from source_metadata import verify_runtime_binding, runtime_declarations
from capture_entry_delivery_rc5 import delivery_rules
from verify_control_rc5 import require, ordinary_path
from validation_lanes import expanded, text_transcripts
from selector_gallery_cases_rc5 import PROVIDERS, PROVIDER_RULES, REVIEW_RULES, verify_additional_provider_events, verify_review_events

DIRECTORY = Path("docs/0.9.0/rc5/route-gallery")
VERSION = runtime_declarations(Path(__file__).resolve().parents[1] / "run.py")["VERSION"]


def route_rules(version):
    """Bind current route/version tokens while preserving the RC4 baseline."""
    match = re.fullmatch(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(?:-rc\.([1-9][0-9]*))?", version)
    require(match is not None, "Unsupported route capture release version")
    package_version = ".".join(match.group(index) for index in (1, 2, 3)) + ("rc" + match[4] if match[4] else "")
    # Each item specifies route scope, status, displayed stream, semantic assertions.
    rules = {
        "source-help": ("target-free", 0, "stdout", ("usage:", "Run without arguments to start the guided review")),
        "source-version": ("target-free", 0, "stdout", ("disktest " + version,)),
        "source-incomplete": ("guard-refusal", 125, "stderr", ("source is incomplete", "entire source bundle")),
        "doctor-human": ("target-free", 0, "stdout", ("host and command capabilities", "No target is opened", "Missing utilities affect")),
        "doctor-json": ("target-free", 0, "stdout", ('"target_accessed": false', '"operation_authorization": false')),
        "doctor-json-error": ("guard-refusal", 2, "stderr", ("--json emits one document", "Choose one")),
        "config-show": ("target-free", 0, "stdout", ("Resolved configuration", "no device selected", "release default", "prior approval")),
        "config-template": ("target-free", 0, "stdout", ('"schema_version": 2', '"preferences"')),
        "config-valid": ("target-free", 0, "stdout", ("valid", "no device selected")),
        "config-invalid": ("guard-refusal", 2, "stdout", ("Unable to continue", "Why:", "Next:")),
        "catalog": ("target-free", 0, "stdout", ("baseline observe", "discard deallocate", "remove detach")),
        "inspect": ("synthetic-observation", 0, "stdout", ("SIMULATION", "No qualification workload was started")),
        "plan": ("synthetic-observation", 0, "stdout", ("SIMULATION", "PLAN ONLY", "no test, self-test, metadata change, write, discard or removal")),
        "pyz-help": ("target-free", 0, "stdout", ("usage:", "Python 3.8+")),
        "pyz-relocated-version": ("target-free", 0, "stdout", ("disktest " + version,)),
        "pyz-incomplete": ("guard-refusal", 125, "stderr", ("source is incomplete", "entire source bundle")),
        "pyz-missing-interpreter": ("guard-refusal", 127, "stderr", ("python3", "No such file")),

        "managed-rc4-preview": ("disposable-installation", 0, "stdout", ("DiskTools install preview", "No installation changes")),
        "managed-rc4-install": ("disposable-installation", 0, "stdout", ("Status: committed", "0.9.0-rc.4")),
        "managed-upgrade": ("disposable-installation", 0, "stdout", ("Status: committed", version)),
        "managed-status": ("disposable-installation", 0, "stdout", ("read-only status", "record-matches", version, "No changes")),
        "managed-version": ("target-free", 0, "stdout", ("disktest " + version,)),
        "managed-repeat": ("disposable-installation", 0, "stdout", ("Status: unchanged",)),
        "managed-rollback-preview": ("disposable-installation", 0, "stdout", ("rollback", "preview", "--apply")),
        "managed-rollback": ("disposable-installation", 0, "stdout", ("rolled-back",)),
        "managed-old-version": ("target-free", 0, "stdout", ("disktest 0.9.0-rc.4",)),
        "managed-reinstall": ("disposable-installation", 0, "stdout", ("Status: committed", version)),
        "managed-recovery-preview": ("disposable-installation", 0, "stdout", ("recover", "preview", "--apply")),
        "managed-uninstall-preview": ("disposable-installation", 0, "stdout", ("No installation changes", "remove")),
        "managed-uninstall": ("disposable-installation", 0, "stdout", ("Status: committed",)),
        "managed-uninstalled-status": ("disposable-installation", 0, "stdout", ("not-installed", "No changes")),
        "installer-invalid-prefix": ("guard-refusal", 2, "stderr", ("Custom installation requires --prefix",)),
        "managed-shell-install": ("disposable-installation", 0, "stdout", ("Status: committed",)),
        "managed-bash-version": ("target-free", 0, "stdout", ("disktest " + version,)),
        "managed-zsh-version": ("target-free", 0, "stdout", ("disktest " + version,)),
        "managed-shell-status": ("disposable-installation", 0, "stdout", ("disktest: record-matches", "lsblk-auto: not-installed")),
        "managed-shell-uninstall": ("disposable-installation", 0, "stdout", ("Status: committed",)),

        "wheel-rc4-install": ("disposable-venv", 0, "stdout", ("Successfully installed disktest-0.9.0rc4",)),
        "wheel-rc4-version": ("target-free", 0, "stdout", ("disktest 0.9.0-rc.4",)),
        "wheel-install": ("disposable-venv", 0, "stdout", ("Successfully installed disktest-" + package_version,)),
        "wheel-missing-venv": ("guard-refusal", 125, "stderr", ("requires an isolated environment", "bin/python")),
        "wheel-downgrade": ("disposable-venv", 0, "stdout", ("Successfully installed disktest-0.9.0rc4",)),
        "wheel-downgraded-version": ("target-free", 0, "stdout", ("disktest 0.9.0-rc.4",)),
        "wheel-reupgrade": ("disposable-venv", 0, "stdout", ("Successfully installed disktest-" + package_version,)),

        "wheel-help": ("target-free", 0, "stdout", ("usage: disktest", "Python 3.8+")),
        "wheel-version": ("target-free", 0, "stdout", ("disktest " + version,)),
        "wheel-uninstall": ("disposable-venv", 0, "stdout", ("Successfully uninstalled disktest-" + package_version,)),
        "sdist-install": ("disposable-venv", 0, "stdout", ("Successfully installed disktest-" + package_version,)),
        "sdist-version": ("target-free", 0, "stdout", ("disktest " + version,)),
        "sdist-uninstall": ("disposable-venv", 0, "stdout", ("Successfully uninstalled disktest-" + package_version,)),

    }
    rules.update({
        "inventory-adaptive": ("fixture-provider", 0, "stdout", ("adaptive", "5 s per route", "FIXTURE ADAPTIVE TABLE", "without elevated disk authority")),
        "inventory-custom": ("fixture-provider", 0, "stdout", ("custom", "explicit invocation", "FIXTURE CUSTOM TABLE")),
        "inventory-stock": ("fixture-provider", 0, "stdout", ("Stock lsblk listing", "FIXTURE STOCK TABLE")),
        "inventory-kernel": ("fixture-provider", 0, "stdout", ("Basic kernel inventory", "/dev/fixture-kernel")),
        "inventory-fallback": ("fixture-provider", 0, "stdout", ("Owned activity has settled", "trying stock lsblk", "FIXTURE STOCK TABLE")),
        "inventory-timeout": ("fixture-provider", 0, "stdout", ("0.35 s per route", "timeout", "Owned activity has settled", "Basic kernel inventory")),
        "inventory-none": ("fixture-provider", 0, "stdout", ("Advisory inventory disabled", "Independent target selection")),
        "inventory-mounted-hold": ("fixture-provider", 0, "stdout", ("Available diagnostics and testing restrictions", "Mounted or held", "No workload, format, write, discard or removal")),
        "inventory-selector": ("fixture-provider", 0, "stdout", ("Page:", "1/2", "2/2", "Choose a row number actually shown", "No matching list entries", "FIXTURE-SERIAL-01-2")),
    })
    rules.update(PROVIDER_RULES)
    rules.update(REVIEW_RULES)
    rules.update(delivery_rules(version))
    if text_transcripts(version):
        schema = 4 if version in ("0.9.0-rc.10", "0.9.0-rc.11", "0.9.0-rc.12") else 3
        rules["config-template"] = ("target-free", 0, "stdout", ('"schema_version": %d' % schema, '"preferences"'))
        rules["inventory-native-auto"] = ("fixture-provider", 0, "stdout",
            ("stock (release default)", "Native lsblk", "FIXTURE STOCK TABLE"))
        rules["inventory-stock"] = ("fixture-provider", 0, "stdout", ("Native lsblk", "FIXTURE STOCK TABLE"))
        rules["inventory-stock-failure"] = ("fixture-provider", 0, "stdout",
                ("lsblk returned 7", "Native inventory unavailable", "Basic kernel inventory", "/dev/fixture-kernel"))
        rules["inventory-stock-deadline"] = ("fixture-provider", 0, "stdout",
                ("0.35 s per route", "Native inventory unavailable", "Basic kernel inventory", "/dev/fixture-kernel"))
        for name in ("inventory-stock-pause-default", "inventory-stock-pause-yes", "inventory-stock-pause-eof", "inventory-stock-pause-term"):
            scope, code, channel, tokens = rules[name]
            rules[name] = (scope, code, channel, tuple("Native lsblk" if token == "Stock lsblk listing" else token for token in tokens))
        rules["inventory-delivered-pyz"] = ("fixture-provider", 0, "stdout",
            ("DELIVERED PORTABLE FIXTURE", "stock (release default)", "DELIVERED FIXTURE STOCK TABLE",
             "Select the physical drive", "DELIVERED-FIXTURE-SELECT-SERIAL", "Quit this run? [No]", "No qualification stage started"))
        scope, code, channel, tokens = rules["review-stale-retry"]
        rules["review-stale-retry"] = (scope, code, channel,
            tuple("Previous target closed" if item == "Closing the reviewed target epoch" else item for item in tokens))
    from delivery_formats import format_schema
    if format_schema(version) == 1:
        rules.pop("review-change-target", None)
    if version in ("0.9.0-rc.10", "0.9.0-rc.11", "0.9.0-rc.12"):
        rules.update({
            "config-valid": ("target-free", 0, "stdout",
                ("no device selected", "8 (preference file)", "no procedure or prior approval")),
            "rc10-correction-witness": ("synthetic-correction", 0, "stdout", (
                "SYNTHETIC LOCAL CORRECTION FIXTURE", "Proposed procedure (not yet approved)",
                "Conditional write domain", "parent bytes 0 through 2147484159 inclusive (2147484160 bytes)",
                "final 512 bytes excluded", "131072 bytes of attempted local writes", "Investigation range (not write authority)",
                "Authorized zero-write range: parent bytes 1610612736 through 1610616831 inclusive (4096 bytes)",
                "write not yet verified", "Verified correction range: parent bytes 1610612736 through 1610616831 inclusive (4096 bytes)",
                "original incident retained")),
            "managed-rc10-reinstall-preview": ("disposable-installation", 0, "stdout", (
                "DiskTest reinstall preview", "Status: preview", "Preview only — no installation changes", version)),
            "managed-rc10-reinstall": ("disposable-installation", 0, "stdout", (
                "DiskTest reinstall apply", "Status: unchanged", "Managed files and selected active version verified", version)),
            "managed-rc10-repair-preview": ("disposable-installation", 0, "stdout", (
                "DiskTest repair preview", "Files: create 1", "Preview only — no installation changes", version)),
            "managed-rc10-repair": ("disposable-installation", 0, "stdout", (
                "DiskTest repair apply", "Files: create 1", "Status: committed", "Managed files and selected active version verified", version)),
            "managed-rc10-reset-preview": ("disposable-installation", 0, "stdout", (
                "DiskTest reset preview", "User data and external products retained", "Preview only — no installation changes", version)),
            "managed-rc10-reset": ("disposable-installation", 0, "stdout", (
                "DiskTest reset apply", "Status: committed", "User data and external products retained", version)),
            "managed-rc10-job-cancel": ("synthetic-installed-workload", 130, "stdout", (
                "SIMULATION - no real device access", "Job history:", "historical evidence; settings only; fresh procedure approval required",
                "DISKTEST ERROR — Testing interrupted; coverage is incomplete", "Full readback: not established")),
            "managed-rc10-job-inspect": ("historical-inspection", 0, "stdout", (
                "Historical job — no target accessed", "State: closed", "Outstanding native intents: 0", "Outstanding local intents: 0",
                "read / read: 0 earlier accepted; 0 last-recorded not invalidated; 2147484160 without historical proof (bytes)",
                "Inspecting grants no permission or runtime credit.")),
        })
    if format_schema(version) == 2:
        rules["managed-status"] = ("disposable-installation", 0, "stdout", ("DiskTest status", "record-matches", version, "No changes"))
        rules["inventory-selector"] = ("fixture-provider", 0, "stdout", ("Page:", "1/2", "2/2", "Choose a row number actually shown",
            "No matching list entries", "FIXTURE-SERIAL-03-2", "2 mounted, protected, or uncertain entries excluded"))
    return rules


RULES = route_rules(VERSION)
INPUTS = ("tools/capture_routes_rc5.py", "tools/verify_route_gallery_rc5.py",
          "tools/capture_entry_delivery_rc5.py", "tools/capture_entry_fixture_rc5.py",
          "tools/capture_inventory_fixture_rc5.py", "tools/capture_selector_fixture_rc5.py", "tools/selector_gallery_cases_rc5.py",
          "tools/capture_delivered_inventory_fixture_rc5.py",
          "tests/test_probe.py", "tests/support/linux_probe.py",
          "tools/build_formats.py", "tools/build_release.py", "tools/build/disktest_build.py",
          "install.py", "tools/disktest_launcher.py", "tests/generate_previews_07.py",
          "tests/generate_previews_06.py", "tests/generate_mock_buffers.py", "tools/source_metadata.py",
          "tools/validation_lanes.py")
if VERSION in ("0.9.0-rc.10", "0.9.0-rc.11", "0.9.0-rc.12"):
    INPUTS += ("tools/capture_rc10_correction.py", "tests/test_rc10_local_remedy.py", "tests/support/read_faults.py",
               "tests/support/local_correction.py")


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def verify_observation(name, status, stdout, stderr, version=None):
    rules = RULES if version is None else route_rules(version)
    scope, code, channel, tokens = rules[name]
    require(type(status) is int and status == code, "Unexpected route status: " + name)
    raw = stdout if channel == "stdout" else stderr
    shown = " ".join(raw.decode("utf-8").split()).lower()
    require(raw and all(" ".join(token.split()).lower() in shown for token in tokens),
            "Actual route output is missing semantic assertions: " + name)
    if name.endswith("-version"):
        require(stdout.decode("utf-8").strip() == tokens[0],
                "Actual route version is not the exact declared version: " + name)
    if name in ("wheel-rc4-install", "wheel-install", "wheel-downgrade", "wheel-reupgrade",
                "wheel-uninstall", "sdist-install", "sdist-uninstall"):
        require(tokens[0] in [line.strip() for line in stdout.decode("utf-8").splitlines()],
                "Actual package route did not report the exact declared version: " + name)
    require(b"Traceback (most recent call last)" not in stdout + stderr, "Unhandled route error: " + name)
    if channel == "stderr":
        require(not stdout, "Refusal polluted stdout: " + name)
    if name in ("doctor-json", "doctor-controlled-json"):
        doc = json.loads(stdout)
        require(doc["report_type"] == "host_capability_inventory" and
                doc["target_accessed"] is False and doc["operation_authorization"] is False,
                "Doctor did not retain target-free document boundary")
        if name == "doctor-controlled-json":
            records = {row["name"]: row for row in doc["tools"]}
            require(records["smartctl"]["status"]=="reported" and records["smartctl"]["returncode"]==0 and
                    records["lsblk"]["status"]=="unverified" and records["lsblk"]["returncode"]==7 and
                    records["fuser"]["status"]=="missing" and records["fuser"]["returncode"] is None,
                    "Controlled doctor states did not match actual probe results")
    if name == "config-template":
        doc = json.loads(stdout)
        version = version or VERSION
        schema = 4 if version in ("0.9.0-rc.10", "0.9.0-rc.11", "0.9.0-rc.12") else 3 if text_transcripts(version) else 2
        require(type(doc["schema_version"]) is int and doc["schema_version"] == schema
                and isinstance(doc["preferences"], dict), "Invalid preference template")
        if version in ("0.9.0-rc.10", "0.9.0-rc.11", "0.9.0-rc.12"):
            expected = dict(read_depth=8, operator_log_dir="", internal_debug_dir="",
                            recovery_state_dir="", qualification_report_dir="")
            require(doc["preferences"] == expected, "Preference journey lost or added an explicit setting")
    if scope == "synthetic-observation":
        require(b"Stage 1/" not in stdout, "Inspect/plan started a qualification workload")
    return raw


def verify_provider_events(name, raw, version=VERSION):
    rows = [json.loads(line) for line in raw.splitlines()]
    require(bool(rows) and [r["sequence"] for r in rows] == list(range(1, len(rows)+1))
            and all(r["payload"].get("authorization") is not True for r in rows),
            "Fixture inventory event order/authority: " + name)
    unresolved = name in ("inventory-pause-term", "inventory-receipt-unresolved")
    active, captures, finished = set(), {}, set()
    for row in rows:
        kind, ident, payload = row["kind"], row.get("command_id"), row["payload"]
        if kind == "command.start":
            require(ident and ident not in active and ident not in finished, "Repeated provider command")
            active.add(ident)
            for stream in ("stdout", "stderr"): captures[(ident,stream)] = (0, hashlib.sha256())
        elif kind == "command.output":
            key = (ident,payload["stream"])
            require(ident in active and key in captures, "Output without open provider capture")
            count, sha = captures[key]
            part = verified_chunk(payload)
            require(count == payload["offset"] and len(part) == payload["bytes"], "Provider byte range")
            sha.update(part); captures[key] = (count+len(part),sha)
        elif kind == "command.stream_close":
            key = (ident,payload["stream"])
            require(ident in active and key in captures, "Provider stream closed twice")
            count, sha = captures.pop(key)
            require(payload["observed_eof"] is (not unresolved) and count == payload["bytes"] and
                    sha.hexdigest() == payload["sha256"], "Provider stream completion/accounting disagrees with custody")
        elif kind == "command.terminal":
            require(ident in active and not any(key[0] == ident for key in captures)
                    and payload["actor_state"] == ("unobserved" if unresolved else "terminated"), "Provider terminal contradicts observed custody")
            active.remove(ident); finished.add(ident)
    require(not active and not captures, "Unsettled provider command")
    expected = {
        "inventory-adaptive": [("adaptive","completed")],
        "inventory-custom": [("custom","completed")],
        "inventory-stock": [("stock","completed")],
        "inventory-fallback": [("custom","failed"),("stock","completed")],
        "inventory-timeout": [("custom","timeout"),("stock","not-launched")],
        "inventory-kernel": [], "inventory-none": [], "inventory-selector": [], "inventory-mounted-hold": [],
    }
    expected.update({"inventory-" + mode: list(outcomes) for mode, outcomes in PROVIDERS.items()})
    expected["inventory-delivered-pyz"] = [("stock" if text_transcripts(version) else "adaptive", "completed")]
    if text_transcripts(version):
        expected["inventory-native-auto"] = [("stock", "completed")]
    terminals = [(r["payload"]["provider"],r["payload"]["status"]) for r in rows
                 if r["kind"] == "inventory.terminal"]
    require(terminals == expected[name], "Provider route did not retain expected observed disposition")
    if name in ("inventory-kernel","inventory-timeout"):
        require(any(r["kind"] == "inventory.kernel" and r["payload"]["status"] == "completed" for r in rows),
                "Missing simulated kernel fixture observation")
    if name == "inventory-selector":
        snapshots = [r["payload"] for r in rows if r["kind"]=="selector.snapshot"]
        choices = [r["payload"] for r in rows if r["kind"]=="selector.choice"]
        require([r["generation"] for r in snapshots] == [1,2] and len(choices)==1 and
                choices[0]["generation"]==2 and choices[0]["row"]==2 and
                choices[0]["requires_fresh_discovery"] is True, "Selected stale/hidden row")
        from delivery_formats import format_schema
        if format_schema(VERSION) == 2:
            require(all(r["eligible_rows"] == 13 and r["rows"] == 15 for r in snapshots) and
                    choices[0]["path"] == "/dev/fixture03",
                    "Mounted/read-only fixture row was selectable or the fresh eligible index was wrong")
    verify_additional_provider_events(name, rows, require, native_auto=text_transcripts(version))
    return len(rows)

def verify_route_gallery(root, version, directory=None):
    root = Path(root).resolve()
    require(runtime_declarations(root / "run.py").get("VERSION") == version,
            "Requested route version differs from the authored runtime")
    if not expanded(version):
        return {"status": "not-applicable"}
    rules = route_rules(version)
    directory = Path(directory).resolve() if directory is not None else ordinary_path(root, DIRECTORY.as_posix())
    require(directory.is_dir(), "Current release requires its route gallery")
    manifest = json.loads((directory / "route-manifest.json").read_text())
    require(manifest["schema"] in (1, 2) and manifest["version"] == version and
            manifest["physical_target_operations"] == 0, "Route evidence scope/schema")
    verify_runtime_binding(manifest, root, require)
    require(manifest["build_runtime_tree_sha256"] == manifest["runtime_tree_sha256"] and
            isinstance(manifest["source_commit"], str) and len(manifest["source_commit"]) == 40,
            "Delivered capture does not bind the same authored runtime")
    require(manifest["generator_inputs"] == {name: digest((root / name).read_bytes()) for name in INPUTS},
            "Route generator inputs changed")
    cases = manifest["cases"]
    require(len(cases) == len(rules) and {row["name"] for row in cases} == set(rules),
            "Missing or repeated route evidence cases")
    files = {"route-manifest.json"}
    for row in cases:
        name = row["name"]
        require(row["scope"] == rules[name][0] and bool(row["command"]) and
                all(isinstance(x, str) for x in row["command"]), "Missing actual route identity: " + name)
        if name in ("managed-upgrade","managed-repeat","managed-reinstall","managed-shell-install",
                    "managed-custom-install","managed-portable-install","managed-companion-reference","managed-external-reference",
                    "managed-rc10-reinstall-preview","managed-rc10-reinstall","managed-rc10-repair-preview","managed-rc10-repair"):
            command = row["command"]
            require("--source" in command and command.index("--source")+1 < len(command)
                    and command[command.index("--source")+1].endswith(".zip"),
                    "Current managed lifecycle was not exercised on delivered source ZIP")
            if version in ("0.9.0-rc.10", "0.9.0-rc.11", "0.9.0-rc.12"):
                selected = manifest.get("installable_sha256")
                require(isinstance(selected, str) and re.fullmatch(r"[0-9a-f]{64}", selected) is not None and
                        "--expected-sha256" in command and command.index("--expected-sha256") + 1 < len(command) and
                        command[command.index("--expected-sha256") + 1] == selected,
                        "Current managed ZIP route lacked the bound selected archive digest")
        if name.startswith("managed-rc10-"):
            command = row["command"]
            if name == "managed-rc10-job-cancel":
                require(Path(command[0]).name == "disktest" and command[1:3] == ["--simulate", "cancel"] and
                        "--no-log" in command and "--no-preferences" in command,
                        "Installed cancellation screen lacks exact explicit simulated scope")
            elif name == "managed-rc10-job-inspect":
                require(Path(command[0]).name == "disktest" and command[1:3] == ["job", "inspect"] and
                        len(command) > 3 and Path(command[3]).name.endswith(".job.jsonl"),
                        "Installed inspection screen lacks the actual job target-free route")
            else:
                require(Path(command[0]).name == "disktest-manage" and
                        ("--apply" in command) is (not name.endswith("-preview")),
                        "Managed maintenance screen lacks deliberate preview/apply distinction")
        by_file = {}
        for record in row["files"]:
            filename = record["file"]
            require(Path(filename).name == filename and filename not in files, "Repeated/invalid route path")
            path = ordinary_path(directory, filename)
            require(path.is_file() and path.stat().st_size <= 8 * 1024 * 1024,
                    "Route artifact missing or exceeds its bound: " + filename)
            data = path.read_bytes()
            require(path.is_file() and len(data) == record["bytes"] and digest(data) == record["sha256"],
                    "Route artifact changed: " + filename)
            files.add(filename); by_file[filename] = data
        stdout, stderr = by_file[name+".stdout"], by_file[name+".stderr"]
        raw = verify_observation(name, row["exit_status"], stdout, stderr, version=version)
        require(by_file[name+".ansi.txt"] == raw, "Rendered source stream is not actual stdout/stderr: " + name)
        if row["scope"] in ("fixture-provider", "fixture-provider-hold"):
            verify_provider_events(name, by_file[name+".events.jsonl"], version)
            if name == "inventory-delivered-pyz":
                witness = next(json.loads(line)["payload"] for line in by_file[name+".events.jsonl"].splitlines()
                               if json.loads(line)["kind"] == "fixture.delivery.archive")
                require(witness["build_commit"] == manifest["source_commit"] and
                        witness["runtime_tree_sha256"] == manifest["build_runtime_tree_sha256"],
                        "Delivered selector fixture does not bind the gallery's actual packaged source")
        elif row["scope"] == "fixture-discovery":
            verify_review_events(name, [json.loads(line) for line in by_file[name+".events.jsonl"].splitlines()], require)
        frames = row["images"]
        require(bool(frames), "Missing route viewport: " + name)
        for frame in frames:
            filename = frame["file"]
            text_only = manifest["schema"] == 2
            view = by_file[filename if text_only else str(Path(filename).with_suffix(".viewport.txt"))]
            require(frame["source_sha256"] == digest(raw) and frame["viewport_sha256"] == digest(view)
                    and type(frame["source_end_byte"]) is int and 0 <= frame["source_end_byte"] <= len(raw),
                    "Route viewport source changed: " + filename)
            if text_only:
                from terminal_cells_evidence import replay_viewport
                require(filename.endswith(".viewport.txt") and frame["columns"] == 100 and frame["rows"] == 42
                        and view == replay_viewport(root, raw, 100, 42, frame["source_end_byte"]),
                        "Route text viewport differs from the actual terminal bytes: " + filename)
            else:
                png = by_file[filename]
                require(png[:8] == b"\x89PNG\r\n\x1a\n"
                        and int.from_bytes(png[16:20], "big") == frame["pixel_width"]
                        and int.from_bytes(png[20:24], "big") == frame["pixel_height"],
                        "Route PNG dimensions changed: " + filename)
    if version in ("0.9.0-rc.10", "0.9.0-rc.11", "0.9.0-rc.12"):
        cancel = next(row for row in cases if row["name"] == "managed-rc10-job-cancel")
        inspection = next(row for row in cases if row["name"] == "managed-rc10-job-inspect")
        history_path = inspection["command"][3]
        cancelled_output = (directory / "managed-rc10-job-cancel.stdout").read_text(encoding="utf-8")
        require(cases.index(cancel) < cases.index(inspection) and
                cancel["command"][0] == inspection["command"][0] and
                "--recovery-state-dir" in cancel["command"] and
                Path(history_path).parent == Path(cancel["command"][cancel["command"].index("--recovery-state-dir")+1]) and
                "".join(history_path.split()) in "".join(cancelled_output.split()),
                "Installed historical inspection is not bound to the actual preceding cancelled job")
    require({p.name for p in directory.iterdir()} == files, "Unbound route gallery member")
    require(manifest["ordinary_account"] is True and manifest["managed_checks"]["operator_file_preserved"] is True
            and manifest["managed_checks"]["preview_no_prefix"] is True
            and manifest["managed_checks"]["fresh_uninstalled_status"] is True
            and manifest["managed_checks"]["shell_profiles_preserved"] is True,
            "Disposable lifecycle isolation assertions absent")
    report = {"status": "passed", "cases": len(cases),
              "images": sum(len(row["images"]) for row in cases), "physical_target_operations": 0}
    if version in ("0.9.0-rc.10", "0.9.0-rc.11", "0.9.0-rc.12"):
        report["installable_sha256"] = manifest["installable_sha256"]
    return report
