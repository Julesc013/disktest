#!/usr/bin/env python3
"""Verify current source or an extracted package using synthetic-only checks.

This verifier accepts no device. Historical receipts are not current evidence.
An optional suite receipt must bind the exact supplied source and fixture bytes.
"""
import argparse
import hashlib
import json
import platform
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from validate_cli08 import runtime_metadata
from source_metadata import runtime_binding, verify_runtime_binding
from verify_control_rc5 import verify_control_gallery
from verify_route_gallery_rc5 import verify_route_gallery
from check_screen_coverage_rc5 import verify as verify_screen_coverage
from screen_prompts_rc5 import prompt_frames
from validation_lanes import expanded, text_transcripts


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_startup_captures(root, version, source_hash, require):
    """Verify executable, transcript, viewport and gallery provenance separately."""
    images = root / 'docs/images'
    if not images.exists():
        require(not expanded(version), 'Current qualification requires actual startup captures')
        return
    capture_file = images / 'startup-manifest.json'
    require(capture_file.is_file(), 'Published startup images include their capture manifest')
    capture = json.loads(capture_file.read_text())
    require(capture.get('schema_version') == 2 and capture.get('complete_matrix') is True,
            'Published captures use the complete versioned terminal matrix')
    require(capture['program_version'] == version and capture['source_sha256'] == source_hash,
            'Startup captures bind the current executable version and source bytes')
    verify_runtime_binding(capture, root, require)
    require(bool(capture['generator_inputs']) and bool(capture['cases']),
            'Startup capture manifest records its generators and actual sessions')
    for name, expected in capture['generator_inputs'].items():
        relative = Path(name)
        path = root / relative
        require(not relative.is_absolute() and '..' not in relative.parts and
                path.is_file() and not path.is_symlink() and digest(path) == expected,
                'Startup capture generator matches: ' + name)
    # This source is independently recovered from the published historical Git
    # commit. Its images remain labelled historical, never current validation.
    historical = {'11a9c73f6b4ba06ad4a1f0494e4e0e94b656e723':
                  ('0.8.1', 'aeba785c263c1794852ba15364172eb72f49b3cb8e78498e96fdc7a18e0a20b1')}
    capture_names, case_names = set(), set()
    def artifact_check(artifact):
        name = artifact['file']
        relative = Path(name)
        path = images / relative
        require(name not in capture_names and not relative.is_absolute() and
                '..' not in relative.parts and path.is_file() and not path.is_symlink() and
                path.stat().st_size == artifact['bytes'] and digest(path) == artifact['sha256'],
                'Captured artifact hash/size matches: ' + name)
        capture_names.add(name)
    for case in capture['cases']:
        name = case['name']
        require(isinstance(name, str) and re.fullmatch(r'[a-z0-9-]+', name) is not None and name not in case_names,
                'Unique bounded terminal case: ' + str(name))
        case_names.add(name)
        require('--simulate' in case['command'] and case['columns'] > 0 and case['rows'] > 0,
                'Captured session uses explicit synthetic hardware: ' + name)
        # Development fault injection is a distinct, auditable entry route.
        # It does not acquire production launch or physical target authority.
        if name.startswith("journal-fault-"):
            fixture = case.get("fault_fixture", {})
            command = case["command"]
            fault = name[len("journal-fault-"):]
            entry = "tests/journal_fault_entry_rc5.py"
            require(fault in ("parent-race", "target-backing", "owner-mismatch", "volatile-backing",
                              "segment-close-sync", "final-close-sync", "report-race") and
                    fixture == {"kind": fault, "entry": entry, "entry_sha256": digest(root / entry),
                                "synthetic": True, "physical_work": False} and
                    capture["generator_inputs"].get(entry) == fixture.get("entry_sha256") and
                    len(command) > 2 and Path(command[1]).parts[-2:] == tuple(Path(entry).parts) and
                    "--journal-fixture" in command and command[command.index("--journal-fixture")+1:][:1] == [fault] and
                    "--simulate" in command and command[command.index("--simulate")+1:][:1] == ["sata-ssd"] and
                    "--interactive" in command,
                    "Fault capture identifies the actual synthetic fixture entry and source bytes: " + name)
        else:
            require("fault_fixture" not in case, "Ordinary capture cannot masquerade as a journal fault fixture")
        expected = historical.get(case.get('historical_commit')) if 'historical_commit' in case else (version, source_hash)
        require(expected is not None and (case['program_version'], case['source_sha256']) == expected,
                'Captured runtime provenance matches current or pinned historical source: ' + name)
        require(name.startswith('baseline-') == ('historical_commit' in case) and bool(case['images']),
                'Current and historical cases are distinct and retain rendered evidence: ' + name)
        for artifact in case['files']:
            artifact_check(artifact)
        raw_name = name + '.ansi.txt'
        require(raw_name in capture_names and name + '.txt' in capture_names,
                'Captured session retains exact bytes and printable transcript: ' + name)
        raw = (images / raw_name).read_bytes()
        for frame in case['images']:
            filename = frame['file']
            viewport = str(Path(filename).with_suffix('.viewport.txt'))
            require(filename in capture_names and viewport in capture_names and
                    frame['source_sha256'] == hashlib.sha256(raw).hexdigest() and
                    type(frame['source_end_byte']) is int and 0 <= frame['source_end_byte'] <= len(raw) and
                    frame['viewport_sha256'] == digest(images / viewport),
                    'Terminal viewport binds its exact transcript and byte offset: ' + filename)
            header = (images / filename).read_bytes()[:24]
            require(header[:8] == b'\x89PNG\r\n\x1a\n' and
                    int.from_bytes(header[16:20], 'big') == frame['pixel_width'] and
                    int.from_bytes(header[20:24], 'big') == frame['pixel_height'],
                    'Terminal PNG dimensions match the rendered viewport: ' + filename)
        if name.startswith("journal-fault-"):
            transcript = (images / (name + ".txt")).read_text(encoding="utf-8")
            require("DEVELOPMENT FIXTURE: " + fault in transcript,
                    "Fault fixture is visibly labelled in its actual emitted output: " + name)
            if fault in ("segment-close-sync", "final-close-sync"):
                partial_name = name + "-partial-active.jsonl"
                require(case["exit_status"] == 2 and case.get("partial_log_retained") is True and
                        partial_name in capture_names and "Evidence incomplete" in transcript and
                        "Log saved and synchronized" not in transcript,
                        "Failed journal close has incomplete delivery, never a saved receipt: " + name)
                events = [json.loads(line) for line in (images / partial_name).read_text(encoding="utf-8").splitlines()]
                require(events and events[-1]["kind"] == "journal.close" and
                        "synchronization follows" in events[-1]["payload"]["status"] and
                        all(event["kind"] != "journal.delivery" for event in events),
                        "Actual partial log has a close request, not its own post-close receipt: " + name)
        prompt_bindings = case.get("prompt_frames", {})
        if prompt_bindings:
            selected = prompt_frames(case["prompts"], {key: record["selector"]
                                                       for key, record in prompt_bindings.items()})
            require(selected == prompt_bindings, "Exact observed prompt and preceding action: " + name)
            for label, binding in selected.items():
                image = [frame for frame in case["images"] if frame["file"] == name + "-" + label + ".png"]
                require(len(image) == 1 and image[0]["source_end_byte"] == binding["byte_offset"],
                        "Retained frame is at the selected actual prompt: " + name + "/" + label)
    require({'hdd-80x50', 'ssd-80x50', 'startup-80x24', 'startup-40x24', 'hdd-40x25',
             'hdd-40x50', 'ssd-120x50', 'ssd-160x50', 'settings-controls',
             'settings-ssd-performance', 'review-routes', 'scoped-exception', 'logging-opt-in',
             'dumb-40x25', 'no-color-80x50', 'resize', 'redirected',
             'diagnostic-gap-default', 'diagnostic-exception', 'diagnostic-exception-narrow',
             'diagnostic-exception-declined', 'diagnostic-exception-cancelled',
             'locked-exception-unavailable', 'diagnostic-command-exception',
             'diagnostic-exception-eof', 'step-pauses', 'diagnostic-safe-limited',
             'hdd-60x30', 'hdd-100x50', 'quit-enter-default', 'quit-interrupt-return',
             'diagnostic-exception-60x30', 'recovery-settings-accepted',
             'recovery-settings-declined', 'keyboard-60x24', 'keyboard-80x24', 'keyboard-100x24',
             'keyboard-no-color-80x24', 'keyboard-light-80x24',
             'prompt-retries-line', 'prompt-retries-keyboard',
             'output-concise', 'output-concise-persistence', 'output-normal', 'output-normal-persistence',
             'output-verbose', 'output-verbose-persistence', 'output-debug', 'output-debug-persistence'}.issubset(case_names),
            'Terminal matrix covers ordinary startup, advanced navigation, terminal modes, scoped exception decisions, validation retries and every verbosity')
    if expanded(version):
        require({'settings-output', 'hpe-required-full-write', '3par'} <= case_names,
                'RC5 capture includes the actual nested log editor, required HPE write and restricted 3PAR')
        journal_cases = {"journal-choice-" + value for value in
                         ("none", "concise", "normal", "verbose", "debug", "default")}
        journal_cases.update({"journal-collision-none", "journal-collision-cancel",
                              "journal-ineligible-destination", "journal-editor-same-back"})
        journal_cases.update("journal-fault-" + fault for fault in
                             ("parent-race", "target-backing", "owner-mismatch", "volatile-backing",
                              "segment-close-sync", "final-close-sync", "report-race"))
        require(journal_cases <= case_names, "RC5 captures all initial recording choices and its explicit failure seams")
        for choice in ("none", "concise", "normal", "verbose", "debug", "default"):
            name = "journal-choice-" + choice
            case = next(row for row in capture["cases"] if row["name"] == name)
            answers = [prompt["answer"] for prompt in case["prompts"] if prompt["prompt"].startswith("Log level")]
            require(answers == ["?", "" if choice == "default" else choice],
                    "Actual initial log choice and help/default interaction: " + name)
            chosen = (("verbose" if version in ("0.9.0-rc.7", "0.9.0-rc.8") else "none") if text_transcripts(version) else "debug") if choice == "default" else choice
            files = [item["file"] for item in case["files"] if item["file"].startswith(name + "-activity.")]
            require(len(files) == (0 if chosen == "none" else 1), "Initial choice has its exact retained log: " + name)
            if files:
                evidence = (images / files[0]).read_text(encoding="utf-8")
                require(("journal.close" in evidence if chosen == "debug" else "Recording: status: close requested" in evidence) and "journal.delivery" not in evidence,
                        "Initial retained log has close request and no post-close receipt: " + name)
                if chosen == "debug":
                    events = [json.loads(line) for line in evidence.splitlines()]
                    require(events[-1]["kind"] == "journal.close" and events[-1]["payload"]["level"] == "debug",
                            "Debug/default choice retained strict JSONL close request: " + name)
        log_case = next(case for case in capture['cases'] if case['name'] == 'settings-output')
        frames = {frame['file']: frame for frame in log_case['images']}
        initial = frames.get('settings-output-startup-log-level.png')
        nested = frames.get('settings-output-logging-detail.png')
        require(initial is not None and nested is not None,
                'Startup and nested recording screens have distinct retained frames')
        prompts = log_case['prompts']
        initial_choices = [p for p in prompts if p['prompt'].startswith(('Log level', 'Log detail'))]
        require(len(initial_choices) >= 2 and initial['source_end_byte'] == initial_choices[0]['byte_offset']
                and nested['source_end_byte'] == initial_choices[-1]['byte_offset']
                and initial['source_end_byte'] < nested['source_end_byte'],
                'Log editor capture binds its later decision, not the initial recording choice')
        editor_index = prompts.index(initial_choices[-1])
        require(editor_index > 0 and prompts[editor_index - 1]['prompt'].startswith('Setting')
                and prompts[editor_index - 1]['answer'].strip() == '2'
                and any(p['prompt'].startswith('Start this procedure') for p in prompts[:editor_index]),
                'Log editor frame follows the actual display/recording menu selection')
        view = (images / 'settings-output-logging-detail.viewport.txt').read_text(encoding='utf-8')
        require('Log level' in view and 'Display and recording' in ' '.join(view.split()),
                'Nested recording viewport includes the actual setting and its group')
        hpe_case = next(case for case in capture['cases'] if case['name'] == 'hpe-required-full-write')
        hpe_text = ' '.join((images / 'hpe-required-full-write.txt').read_text().split())
        require(hpe_case['exit_status'] == 0 and
                all(value in hpe_text for value in ('Full zero write: COMPLETE',
                    'persistence barriers completed', 'Full readback: COMPLETE — independent zero comparison')),
                'RC5 required HPE zero write establishes persisted coverage and independent full comparison')
        specialist_case = next(case for case in capture['cases'] if case['name'] == '3par')
        specialist_text = ' '.join((images / '3par.txt').read_text().split())
        require(specialist_case['exit_status'] == 3 and
                'Specialist preservation' in specialist_text and
                'Full readback: full logical read complete' in specialist_text and
                'Not qualified for release' in specialist_text,
                'RC5 3PAR read evidence does not waive a required forbidden full write')
        for name in ('3par-read', 'emc-read', 'sun'):
            case = next(case for case in capture['cases'] if case['name'] == name)
            text = ' '.join((images / (name + '.txt')).read_text().split())
            require(case['exit_status'] == 4 and
                    'Full logical read completed; specialist acceptance remains' in text and
                    'Full readback: full logical read complete' in text and
                    'Full zero write: COMPLETE' not in text,
                    'RC5 specialist route credits a read without writes or false acceptance: ' + name)
        # Actual edited choices and independent output delivery, not merely
        # visited labels or assumed fixture defaults.
        required_journeys = {
            "work-order-declined": ("returned-order",),
            "change-drive-review": ("fresh-selection","fresh-work-order","fresh-start"),
            "selector-journey": ("initial-device", "no-matches", "invalid-row", "refreshed-list", "identity-declined"),
            "settings-typed-edits": ("explicit-selftest", "invalid-sample", "step-timeout"),
            "settings-ssd-discard": ("discard-off", "discard-on"),
            "settings-thermal": ("cooldown", "recovery-ask"),
            "settings-display-editors": ("colour", "input"),
            "recording-transitions": ("start-summary", "change-full", "stop", "restart"),
            "logging-destination-conflict": ("conflict-action", "replacement-destination"),
            "report-journey": ("report-setting", "report-conflict", "completed-details", "completed-conflict", "completed-saved"),
        }
        for name, expected_frames in required_journeys.items():
            require(name in case_names, "RC5 required decision journey: " + name)
            observed = next(case for case in capture["cases"] if case["name"] == name)
            require(all(frame in observed.get("prompt_frames", {}) for frame in expected_frames),
                    "RC5 actual variant prompt bindings: " + name)
        conflict_view = (images / "logging-destination-conflict-conflict-action.viewport.txt").read_text(encoding="utf-8")
        require("Change destination" in conflict_view and "No activity file" in conflict_view
                and "Change drive" not in conflict_view,
                "Logging destination collision offers destination actions, not drive selection")
        segments = [json.loads(line) for line in (images / "recording-transitions-complete.jsonl").read_text().splitlines()]
        require(bool(segments) and [row["sequence"] for row in segments] ==
                list(range(segments[0]["sequence"], segments[-1]["sequence"] + 1)),
                "Complete changed segment has continuous exact retained sequence")
        bounds = [r["payload"] for r in segments if r["kind"] == "journal.capture_boundary"]
        opened = [r["payload"] for r in segments if r["kind"] == "journal.open"]
        require(len(bounds) == len(opened) == 1 and bounds[0]["previous_level"] == "concise"
                and bounds[0]["new_level"] == "debug" and
                opened[0]["first_retained_sequence"] == segments[0]["sequence"] and
                segments[-1]["kind"] == "journal.close"
                and any(r["kind"] == "journal.segment_change" and r["payload"]["new_level"] == "none"
                        for r in segments), "Retained debug segment binds actual previous summary and stop boundary")
        reports = [json.loads((images / ("report-journey-" + name + ".json")).read_text())
                   for name in ("approved", "late")]
        require(all(r["simulated"] is True and r["assessment"]["exit_code"] == 0 for r in reports)
                and reports[0]["assessment"] == reports[1]["assessment"]
                and reports[0]["coverage"] == reports[1]["coverage"],
                "Early and late actual synthetic reports retain one assessment and exact coverage")
        report_text = " ".join((images / "report-journey.txt").read_text().split())
        require("Report delivery: FAILED" in report_text and "assessed drive result is unchanged" in report_text
                and all(digest(images / ("report-journey-" + name + ".json")) in report_text
                        for name in ("approved", "late")),
                "Actual captured report hashes and separate conflict outcome")
        # RC5's newly adopted screens must identify the actual decision and
        # frame, not just a generated filename or matching image dimensions.
        screen_assertions = {
            "preservation-review": {
                "preservation": ("Adopt the data preservation plan", ("Adopt the data preservation plan [No]",)),
                "returned-start": ("Start this procedure", ("Start this procedure [No]",))},
            "strict-engine-editor": {
                "engine-policy": ("Full-read engine selection", ("Full-read engine selection", "Preferred", "Strict"))},
            "inventory-settings": {
                "inventory-mode": ("Startup advisory inventory", ("Auto | Adaptive | Stock | Kernel | Custom | None",)),
                "inventory-timeout": ("Inventory deadline seconds", ("Inventory deadline seconds", "0.1..30")),
                "inventory-command": ("Custom inventory argument list", ("Current literal arguments", "Custom inventory argument list [keep]"))},
            "reviewed-classification": {
                "classification": ("Review this exact part as generic", ("Review this exact part as generic [No]",)),
                "classification-confirm": ("Type the serial and site review reference", (
                    "Exact confirmation", "SIM-SAS-4KN-PI2 FIXTURE-REVIEW", "Type the serial and site review reference:"))}}
        for name, assertions in screen_assertions.items():
            require(name in case_names, "RC5 required added screen journey: " + name)
            case = next(item for item in capture["cases"] if item["name"] == name)
            require(case["exit_status"] == 130, "Review journey declines actual qualification: " + name)
            for frame, (prompt, tokens) in assertions.items():
                filename = name + "-" + frame + ".png"
                matched = [item for item in case["images"] if item["file"] == filename]
                require(len(matched) == 1, "Required screen frame is unique: " + filename)
                item = matched[0]
                require(any(p["prompt"].startswith(prompt) and p["byte_offset"] == item["source_end_byte"]
                            for p in case["prompts"]),
                        "Frame binds the actual corresponding prompt offset: " + filename)
                viewport = " ".join((images / (name + "-" + frame + ".viewport.txt")).read_text().split())
                require(all(token in viewport for token in tokens), "Actual screen semantics: " + filename)
        reviewed = next(item for item in capture["cases"] if item["name"] == "reviewed-classification")
        require(reviewed.get("classification_fixture", {}).get("synthetic") is True and
                reviewed["classification_fixture"].get("actual_site_evidence") is False and
                reviewed["classification_fixture"].get("sha256") == digest(images / "reviewed-classification-input.policy.json"),
                "Classification capture binds explicitly fabricated policy input")
        for name in ("preservation-review", "reviewed-classification"):
            transcript = " ".join((images / (name + ".txt")).read_text().split())
            require("Proposed procedure (not yet approved)" in transcript and
                    ("no qualification stage executed" in transcript.lower() or "not started" in transcript.lower()),
                    "Changed-scope review never starts a qualification stage: " + name)
            proposed = transcript.split("Proposed procedure (not yet approved)", 1)[1]
            decision = "Review this exact part as generic" if name == "reviewed-classification" else "Adopt the data preservation plan"
            require("Work order confirmed for this procedure" not in proposed.split(decision, 1)[0],
                    "New scope preview does not claim prior work-order confirmation: " + name)
    artifact_check(capture['gallery'])
    require({path.name for path in images.iterdir() if path.is_file()} ==
            capture_names | {'startup-manifest.json'},
            'Published image directory contains only manifest-bound current or pinned historical artifacts')
    summary = capture['summary']
    require(summary['sessions'] == len(capture['cases']) and
            summary['images'] == sum(len(case['images']) for case in capture['cases']) and
            summary['prompts'] == sum(len(case['prompts']) for case in capture['cases']) and
            summary['physical_hardware_qualified'] is False,
            'Terminal summary counts actual evidence without claiming hardware qualification')


def verify_checksums(root, require):
    """Check exact relative membership; nested SHA256SUMS are ordinary payloads."""
    checksum_status = 'not present: source-tree check only'
    checksum_file = root / 'SHA256SUMS'
    if checksum_file.exists():
        names = set()
        for line in checksum_file.read_text().splitlines():
            expected, name = line.split('  ', 1)
            relative = Path(name)
            require(re.fullmatch(r'[0-9a-f]{64}', expected) is not None and
                    name not in names and not relative.is_absolute() and
                    '..' not in relative.parts and name != 'SHA256SUMS',
                    'Unique bounded checksum path: ' + name)
            names.add(name)
            path = root / relative
            require(path.is_file() and not path.is_symlink() and digest(path) == expected,
                    'Delivered checksum matches: ' + name)
        actual = {str(p.relative_to(root)) for p in root.rglob('*')
                  if p.is_file() and '.git' not in p.relative_to(root).parts and
                  '__pycache__' not in p.relative_to(root).parts and p.relative_to(root).as_posix() != 'SHA256SUMS'}
        require(actual == names, 'Checksum manifest covers every delivered payload file exactly once')
        checksum_status = 'verified %d payload files' % len(names)

    return checksum_status


def verify_suite_outcomes(report, require):
    """Current method-level receipt formats must retain exact unique outcomes."""
    schema = report.get("schema")
    require(schema in (1, 2, 3), "Unsupported supplied suite receipt schema")
    if schema in (2, 3):
        outcomes = report.get("test_outcomes", [])
        identifiers = [row.get("test_id") for row in outcomes]
        require(report.get("test_outcomes_complete_and_unique") is True and
                len(outcomes) == report["test_methods_run"] and
                all(isinstance(name,str) and name for name in identifiers) and
                len(set(identifiers)) == len(identifiers) and
                all(row.get("status") in ("passed","skipped","expected_failure") for row in outcomes),
                "Supplied suite receipt records one explicit successful disposition per executed method")


def verify(root, suite_report=None):
    root = root.resolve()
    source = root / 'disktest.py'
    source_hash = digest(source)
    version, _scenarios = runtime_metadata(source)
    checks = []

    def require(value, message):
        if not value:
            raise AssertionError(message)
        checks.append(message)

    required = ('README.md', 'disktest.py', 'policy.example.json',
                'preferences.example.json', 'docs/ARCHITECTURE.md',
                'docs/WORKSHOP_PROCEDURE.md', 'docs/SETTINGS_AND_POLICY.md',
                'docs/DIAGNOSTICS_AND_LIMITS.md', 'docs/RECOVERY.md',
                'docs/RELEASE_' + version + '.md', 'tests/run_suite_08.py')
    require(all((root / name).is_file() for name in required),
            'Current runtime, usage, recovery, release and regression files exist')

    broken = []
    for document in [root / 'README.md'] + sorted((root / 'docs').glob('*.md')):
        for target in re.findall(r'\]\(([^)]+)\)', document.read_text(encoding='utf-8')):
            if '://' in target or target.startswith(('#', 'mailto:')):
                continue
            target = target.split('#', 1)[0]
            if target and not (document.parent / target).exists():
                broken.append(str(document.relative_to(root)) + ': ' + target)
    require(not broken, 'README/document relative links resolve' +
            (': ' + repr(broken) if broken else ''))

    if (root / "tools/check_public_markdown.py").is_file():
        from check_public_markdown import check as check_markdown
        formatting = check_markdown(root, version)
        require(not formatting, "Public prose wraps naturally and release body starts with substance" +
                (": " + "; ".join(formatting) if formatting else ""))

    control_captures = None
    if text_transcripts(version):
        # This is a source/package check, not an execution receipt. The full
        # text catalogs are independently replayed from CI-retained bytes in
        # assemble_validation; publication refuses a missing/currently failed
        # text acceptance receipt. Historical image hashes cannot satisfy it.
        for name in ("capture_transcripts_rc7.py", "capture_startup.py", "capture_control_rc5.py",
                     "capture_routes_rc5.py", "verify_rc7_text.py", "terminal_cells_evidence.py"):
            require((root / "tools" / name).is_file(), "Current text acceptance harness: " + name)
    else:
        verify_startup_captures(root, version, source_hash, require)
        control_captures = verify_control_gallery(root, version)
        if control_captures is not None:
            require(True, 'Supplemental control gallery verified: ' + control_captures['scope'])
        if expanded(version):
            route_checks = verify_route_gallery(root, version)
            require(route_checks['status'] == 'passed', 'Actual non-workload/delivery route captures')
            screen_coverage = verify_screen_coverage(root, require_complete=True)
            require(screen_coverage["registered_screens"] == 82,
                    "Registered screen map checked: %s representative screens, %s bindings, %s closed; open contracts remain explicit" %
                    (screen_coverage["with_representative_frames"], screen_coverage["semantic_frame_bindings"],
                     screen_coverage["closed_screen_contracts"]))

    field = root / 'tests/fixtures/field_08'
    replay = json.loads((field / 'FIELD_REPLAY.json').read_text())
    catalog = json.loads((field / 'DRIVE_CASES.json').read_text())
    completed = json.loads((field / 'completed/PROVENANCE.json').read_text())
    require(len(catalog['cases']) == 22 and
            len({row['serial'] for row in catalog['cases']}) == 22,
            'Anonymized catalog preserves 22 distinct target cases')
    require(len(replay['raw_discovery_replays']) == 5 and
            len(replay['kernel_scope_replays']) == 22 and len(completed['cases']) == 3,
            'Five anonymized response fixtures, 22 events and three completion excerpts exist')
    require(all(row['serial'].startswith('FIELD08-') for row in catalog['cases']) and
            'anonymization' in replay and 'anonymization' in completed,
            'Distributed field fixtures explicitly identify synthetic identities and transformation')
    for row in replay['raw_discovery_replays']:
        data = row['smart_raw_json'].encode('utf-8')
        require(hashlib.sha256(data).hexdigest() == row['smart_raw_sha256'] and
                len(data) == row['smart_raw_bytes'],
                'Distributed response hash/size: ' + row['serial'])
    for row in completed['cases']:
        path = field / 'completed' / row['fixture_file']
        require(digest(path) == row['sha256'] and path.stat().st_size == row['bytes'],
                'Distributed completion hash/size: ' + row['serial'])

    manifest_file = root / 'RELEASE_MANIFEST.json'
    if manifest_file.exists():
        manifest = json.loads(manifest_file.read_text())
        require(manifest['schema'] == 1 and manifest['version'] == version and
                manifest['runtime_sha256'] == source_hash and
                re.fullmatch(r'[0-9a-f]{40}', manifest['commit']) is not None and
                re.fullmatch(r'[0-9a-f]{40}', manifest['tree']) is not None and
                manifest['physical_qualification'] is False,
                'Package manifest identifies source commit/tree and current runtime without a hardware claim')
        payload_names = set()
        for row in manifest['files']:
            name = row['path']
            path = Path(name)
            require(name not in payload_names and not path.is_absolute() and
                    '..' not in path.parts and name not in ('RELEASE_MANIFEST.json', 'SHA256SUMS'),
                    'Unique bounded release manifest path: ' + name)
            payload_names.add(name)
            path = root / path
            require(path.is_file() and not path.is_symlink() and
                    path.stat().st_size == row['bytes'] and digest(path) == row['sha256'],
                    'Release manifest hash/size matches: ' + name)
        require(bool(payload_names) and 'disktest.py' in payload_names,
                'Release manifest includes the executable payload')

    checksum_status = verify_checksums(root, require)

    suite = None
    if suite_report is not None:
        report = json.loads(suite_report.read_text())
        verify_runtime_binding(report, root, require)
        require(report['status'] == 'passed' and report['suite_successful'] and
                report['source_tests_and_fixtures_unchanged'] and
                report['source_sha256'] == source_hash and
                report['failure_entries'] == report['error_entries'] == 0 and
                not report['unexpected_successes'],
                'Supplied suite receipt passed against unchanged current source')
        inputs = dict(report['test_source_hashes'])
        inputs.update(report['fixture_and_config_hashes'])
        inputs.update(report.get('tool_source_hashes', {}))
        expected_support = {'install.py': digest(root / 'install.py')} if (root / 'install.py').is_file() else {}
        require(report.get('support_source_hashes', {}) == expected_support,
                'Supplied suite receipt binds the exact installed support source')
        inputs.update(report.get('support_source_hashes', {}))
        inputs.update(report.get('document_hashes', {}))
        require(all((root / name).is_file() and digest(root / name) == expected
                    for name, expected in inputs.items()),
                'Supplied suite receipt binds the current tests, fixtures, tools and configuration')
        verify_suite_outcomes(report, require)
        suite = {'sha256': digest(suite_report), 'python_version': report['python_version'],
                 'test_methods_run': report['test_methods_run'], 'skips': report['skips']}

    cases = ((['--version'], 0, 'disktest ' + version),
             (['--simulate', 'sata-hdd'], 0, 'Required tests completed'),
             (['--simulate', 'sata-ssd'], 0, 'Required tests completed'),
             (['--simulate', 'hpe-hdd'], 0, 'Required tests completed'),
             (['--simulate', 'encrypted-layout', '--plan-only'], 0, 'PLAN ONLY: no test'),
             (['--simulate', 'hot-hdd'], 0, 'Required tests completed'),
             (['--simulate', 'hot-hdd', '--max-temperature', '55', '--cooldown-seconds', '0'],
              3, 'Testing incomplete: temperature needs attention'),
             (['--simulate', 'nvme-temperature'], 3, 'Testing incomplete: temperature needs attention'))
    runs = []
    for options, expected_code, expected in cases:
        options = list(options)
        if '--simulate' in options:
            options += ['--yes', '--job-checked', '--allow-destructive', '--no-log', '--color', 'never']
        argv = [sys.executable, '-I', '-B', str(source)] + options
        result = subprocess.run(argv, text=True, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, timeout=30)
        output = result.stdout + result.stderr
        require(result.returncode == expected_code and expected in result.stdout and
                'Traceback' not in output, 'Delivered synthetic CLI: ' + ' '.join(options))
        runs.append({'options': options, 'exit_status': result.returncode,
                     'expected_exit_status': expected_code, 'expected_text': expected,
                     'stdout_sha256': hashlib.sha256(result.stdout.encode()).hexdigest(),
                     'stderr_sha256': hashlib.sha256(result.stderr.encode()).hexdigest()})
    require(digest(source) == source_hash, 'Runtime remained unchanged through verification')
    return {'schema': 2, **runtime_binding(root),
            'release': version, 'status': 'passed', 'runtime_sha256': source_hash,
            'utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
            'python_version': platform.python_version(), 'check_count': len(checks),
            'checks': checks, 'checksums': checksum_status, 'suite_receipt': suite,
            'control_captures': control_captures,
            'cli_runs': runs, 'physical_qualification_performed': False,
            'scope': 'Current files, anonymized fixture integrity and synthetic executable checks; '
                     'no physical target or hardware qualification'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parent.parent)
    parser.add_argument('--output', required=True, type=Path,
                        help='Write the receipt outside a checksummed payload')
    parser.add_argument('--suite-report', type=Path,
                        help='Optional fresh tests/run_suite_08.py receipt; stale inputs are rejected')
    args = parser.parse_args()
    result = verify(args.root, args.suite_report)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + '\n')
    print('DiskTest %s verification passed: %d checks' % (result['release'], result['check_count']))
    print('Launcher SHA-256:', result['runtime_sha256'])
    print('Runtime tree SHA-256:', result['runtime_tree_sha256'])
    print('Physical qualification: not performed')
    return 0


if __name__ == '__main__':
    sys.exit(main())
