"""Additional exact inventory/selector routes and bounded signal fixture capture."""
import os
from pathlib import Path
import pty
import selectors
import signal
import subprocess
import time

# Only literal owned fixture arguments; no host device node is opened.
# Anchors identify a real emitted terminal boundary (not a manufactured frame).
# These case names are shared by generation and independent semantic verification.
PROVIDERS = {
    "adaptive-select": (("adaptive", "completed"),),
    "stock-failure": (("stock", "unavailable"),),
    "stock-deadline": (("stock", "unavailable"),),
    "pause-default": (("custom", "completed"),),
    "pause-yes": (("custom", "completed"),),
    "pause-eof": (("custom", "completed"),),
    "pause-term": (("custom", "unresolved"),),
    "receipt-unresolved": (("custom", "unresolved"),),
    "stock-pause-default": (("stock", "interrupted"),),
    "stock-pause-yes": (("stock", "interrupted"),),
    "stock-pause-eof": (("stock", "interrupted"),),
    "stock-pause-term": (("stock", "stopped"),),
}


def provider(scope, tokens):
    return (scope, 0, "stdout", tokens)


PROVIDER_RULES = {
    "inventory-adaptive-select": provider("fixture-provider", ("FIXTURE ADAPTIVE TABLE", "Select the physical drive", "FIXTURE-SELECT-SERIAL", "FIXTURE MODEL INDEPENDENT")),
    "inventory-stock-failure": provider("fixture-provider", ("Stock lsblk: exit 7", "owned activity has settled", "Basic kernel inventory", "/dev/fixture-kernel")),
    "inventory-stock-deadline": provider("fixture-provider", ("0.35 s per route", "Stock lsblk: deadline reached", "owned activity has settled", "/dev/fixture-kernel")),
    "inventory-pause-default": provider("fixture-provider", ("pause requested", "Advisory activity has settled", "Continue to independent target selection [No]", "Operator declined continuation")),
    "inventory-pause-yes": provider("fixture-provider", ("pause requested", "Advisory activity has settled", "Continue to independent target selection [No]", "FIXTURE-SELECT-SERIAL")),
    "inventory-pause-eof": provider("fixture-provider", ("pause requested", "Continue to independent target selection [No]", "Input ended", "No replacement provider or target work")),
    "inventory-pause-term": provider("fixture-provider-hold", ("SIGTERM", "Inventory stopped; no target selected", "No replacement provider or target work")),
    "inventory-receipt-unresolved": provider("fixture-provider-hold", ("External inventory custody or terminal receipt unresolved", "No replacement provider or target work")),
    "inventory-stock-pause-default": provider("fixture-provider", ("Stock lsblk listing", "Advisory activity has settled", "Continue to independent target selection [No]", "Operator declined continuation")),
    "inventory-stock-pause-yes": provider("fixture-provider", ("Stock lsblk listing", "Advisory activity has settled", "Continue to independent target selection [No]", "FIXTURE-SELECT-SERIAL")),
    "inventory-stock-pause-eof": provider("fixture-provider", ("Stock lsblk listing", "Continue to independent target selection [No]", "Input ended", "No replacement provider or target work")),
    "inventory-stock-pause-term": provider("fixture-provider", ("Stock lsblk listing", "SIGTERM", "Inventory stopped; no target selected", "No replacement provider or target work")),
    "inventory-delivered-pyz": provider("fixture-provider", ("DELIVERED PORTABLE FIXTURE", "adaptive (release default); 5 s per route", "DELIVERED FIXTURE ADAPTIVE TABLE", "Select the physical drive", "DELIVERED-FIXTURE-SELECT-SERIAL", "Quit this run? [No]", "No qualification stage started")),
}


def review(*tokens):
    return ("fixture-discovery", 0, "stdout", ("SYNTHETIC fixture review",) + tokens)


REVIEW_RULES = {
    "review-stable-empty": review("No matching list entries", "no drive is guessed", "Selected drive", "Serial: SNA"),
    "review-stable-unavailable": review("Internal target list is unavailable", "No matching list entries", "no drive is guessed", "Serial: SNA"),
    "review-stable-malformed": review("Native selector observations unavailable", "malformed device list", "Internal target list is unavailable", "Serial: SNA"),
    "review-stale-retry": review("Selected inventory row changed (serial). No work approved", "no drive is guessed", "Simulation accepts only its fixture device reference", "Operator confirmed quit"),
    "review-change-target": review("Previous target closed", "qualification-report destination is cleared for the new target",
                                     "Choose the next physical drive", "Serial: SIM-SATA-SSD", "Not started"),
    "review-layout-signature": review("1 partition; signatures: ext4", "contents have not been inspected", "Detected partitions: 1", "including unmounted partitions", "Recognized existing storage signatures"),
    "review-layout-unknown": review("Signature evidence incomplete", "Incomplete signature evidence is not an empty disk"),
    "review-layout-unrecognized": review("No recognized signatures", "not proof that the drive is empty"),
    "review-system-root": review("Active use observed; dependent tests are held", "root mount in visible namespace", "No workload, format, write, discard or removal"),
    "review-swap": review("Active use observed; dependent tests are held", "swap backing", "An active swap file/device is backed by this target", "No workload, format, write, discard or removal"),
    "review-active-member": review("Active use observed; dependent tests are held", "mounted Btrfs filesystem member", "No workload, format, write, discard or removal"),
    "review-namespace-unknown": review("Current use not fully established", "mount namespace returned malformed mount information", "No workload, format, write, discard or removal"),
    "review-specialist-read": review("Specialist preservation: diagnostics and a qualified full logical read", "no host writes", "Manual handoff is informational only"),
    "review-security-locked": review("security is enabled and locked", "no automatic unlock or erasure", "No workload, format, write, discard or removal"),
    "review-native-unsupported": review("Logical data length 520 B is not supported", "No workload, format, write, discard or removal", "Manual handoff is informational only"),
    "review-media-unknown": review("Media technology is not established", "use full read and diagnostics", "No host data writes are planned"),
    "review-health-gap-recheck": review("unavailable; this is not a healthy-drive result", "Investigating current setup", "No format, erase, unlock, reset or workload"),
    "review-health-gap-refused": review("unavailable; this is not a healthy-drive result", "Recheck not started", "Optional recovery is disabled"),
}

# A frame ends at the first full output line containing the anchor. For these
# routes the relevant card/warning is within the 42-line retained viewport.
FRAME_ANCHORS = {
    "inventory-pause-default": (("continuation", b"Continue to independent target selection [No]:"),),
    "inventory-pause-yes": (("continuation", b"Continue to independent target selection [No]:"),),
    "inventory-pause-eof": (("continuation", b"Continue to independent target selection [No]:"),),
    "inventory-stock-pause-default": (("continuation", b"Continue to independent target selection [No]:"),),
    "inventory-stock-pause-yes": (("continuation", b"Continue to independent target selection [No]:"),),
    "inventory-stock-pause-eof": (("continuation", b"Continue to independent target selection [No]:"),),
    "inventory-delivered-pyz": (("selector", b"Device:"),),
    "review-stable-empty": (("blank-selector", b"Device: Enter an exact device name"),),
    "review-stable-unavailable": (("blank-selector", b"Device: Enter an exact device name"),),
    "review-stable-malformed": (("blank-selector", b"Device: Enter an exact device name"),),
    "review-stale-retry": (("stale", b"Select the device again [No]:"), ("retry-blank", b"Device: Enter an exact device name"),
                            ("invalid-reference", b"Simulation accepts only its fixture device reference"),
                            ("back", b"Device [/dev/sdz]:")),
    "review-change-target": (("transition", b"choose it again explicitly."), ("new-target", b"Serial: SIM-SATA-SSD")),
    "review-layout-signature": (("layout", b"changes may destroy their contents."),),
    "review-layout-unknown": (("layout", b"empty disk and cannot waive a preservation hold."),),
    "review-layout-unrecognized": (("layout", b"not proof that the drive is empty"),),
    "review-system-root": (("hold", b"verdict is established."),),
    "review-swap": (("hold", b"verdict is established."),),
    "review-active-member": (("hold", b"verdict is established."),),
    "review-namespace-unknown": (("hold", b"verdict is established."),),
    "review-specialist-read": (("preservation", b"or array mutation will be executed"),),
    "review-security-locked": (("hold", b"verdict is established."),),
    "review-native-unsupported": (("hold", b"verdict is established."),),
    "review-media-unknown": (("preservation", b"payload or metadata writes are inferred"),),
    "review-health-gap-recheck": (("retained-health", b"unavailable; this is not a healthy-drive result"),),
    "review-health-gap-refused": (("retained-health", b"unavailable; this is not a healthy-drive result"),),
}


def run_signal_fixture(argv, *, cwd, env, ready, mode):
    """Send an actual signal to the directly-owned, observed fixture process.

    stdin is a private PTY so the local-I/O supervisor observes a real
    interactive SIGINT. Wait for the completed prompt before a single answer.
    Only a bounded ordinary provider and the child wrapper can run here.
    """
    if mode == "delivered-pyz":
        return run_delivered_inventory_fixture(argv, cwd=cwd, env=env)
    original_mode = mode
    stock = mode.startswith("stock-pause-")
    if stock:
        mode = mode[len("stock-"):]
    if mode not in ("pause-default", "pause-yes", "pause-eof", "pause-term"):
        raise ValueError("Unknown signal fixture mode")
    release = ready.with_suffix(".release")
    if ready.exists() or release.exists():
        raise RuntimeError("Signal fixture requires fresh, private rendezvous paths")
    needs_release = not stock and mode != "pause-term"
    master, slave = pty.openpty()
    process = None
    mux = selectors.DefaultSelector()
    streams = {"stdout": bytearray(), "stderr": bytearray()}
    sent_signal = sent_answer = sent_row = sent_release = False
    started = time.monotonic()

    def failed(reason):
        # Preserve the actual bounded output on a failed witness; never turn
        # an interrupted/early process into a synthetic successful capture.
        detail = {"mode":original_mode, "returncode":process.poll() if process is not None else None,
                  "ready":ready.exists(), "sent_signal":sent_signal, "sent_release":sent_release,
                  "sent_answer":sent_answer, "sent_row":sent_row}
        return RuntimeError(reason + ": " + repr(detail) +
                            "\nActual stdout (last 4096 bytes):\n" + bytes(streams["stdout"][-4096:]).decode("utf-8","replace") +
                            "\nActual stderr (last 4096 bytes):\n" + bytes(streams["stderr"][-4096:]).decode("utf-8","replace"))
    try:
        process = subprocess.Popen([str(value) for value in argv], stdin=slave, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, cwd=str(cwd), env=env)
        os.close(slave)
        slave = None
        for name in streams:
            pipe = getattr(process, name)
            os.set_blocking(pipe.fileno(), False)
            mux.register(pipe, selectors.EVENT_READ, name)
        while mux.get_map() or process.poll() is None:
            if time.monotonic() - started > 15:
                raise failed("Signal fixture output/settlement exceeded bounded capture time")
            if not sent_signal and ready.is_file() and process.poll() is None:
                process.send_signal(signal.SIGTERM if mode == "pause-term" else signal.SIGINT)
                sent_signal = True
            for key, _events in mux.select(.02):
                part = os.read(key.fd, 65536)
                if not part:
                    mux.unregister(key.fileobj)
                else:
                    streams[key.data].extend(part)
            if needs_release and sent_signal and not sent_release and (
                    b"pause requested; this local operation must reach its boundary first" in b" ".join(streams["stdout"].split())):
                # Actual merged runtime acknowledged the signal. Release this
                # specific private fixture, allowing genuine owned settlement.
                release.write_text("observed pause request\n")
                sent_release = True
            if mode != "pause-term" and not sent_answer and (sent_release or not needs_release) and b"Continue to independent target selection [No]:" in streams["stdout"]:
                os.write(master, {"pause-default": b"\n", "pause-yes": b"yes\n", "pause-eof": b"\x04"}[mode])
                sent_answer = True
            if mode == "pause-yes" and sent_answer and not sent_row and b"Device:" in streams["stdout"]:
                os.write(master, b"1\n")
                sent_row = True
            if sum(map(len, streams.values())) > 1024 * 1024:
                raise failed("Signal fixture output exceeds bound")
        if (not sent_signal or (needs_release and not sent_release) or (mode != "pause-term" and not sent_answer) or
                (mode == "pause-yes" and not sent_row)):
            raise failed("Required actual signal/decision witness not observed")
        return subprocess.CompletedProcess(argv, process.wait(), bytes(streams["stdout"]), bytes(streams["stderr"]))
    finally:
        mux.close()
        if process is not None:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=8)  # wrapper retains settling of its owned bounded provider
            process.stdout.close()
            process.stderr.close()
        if slave is not None:
            os.close(slave)
        os.close(master)


def verify_additional_provider_events(name, rows, require, native_auto=False):
    mode = name[len("inventory-"):]
    if mode == "delivered-pyz":
        verify_delivered_provider_events(rows, require, native_auto)
        return
    if mode not in PROVIDERS:
        return
    stock_interrupt = mode.startswith("stock-pause-")
    if stock_interrupt:
        mode = mode[len("stock-"):]
    choices = [r for r in rows if r["kind"] == "selector.choice"]
    selectors_seen = [r for r in rows if r["kind"] == "inventory.selector"]
    commands = [r for r in rows if r["kind"] == "command.start"]
    terminals = [r for r in rows if r["kind"] == "inventory.terminal"]
    admissions = [r for r in rows if r["kind"] == "inventory.continuation"]
    if stock_interrupt:
        native = next(r for r in rows if r["kind"] == "command.terminal")["payload"]
        require(native["actor_state"] == "terminated" and native["cleanup_causes"] == [] and
                (native["stop_details"].get("stock_advisory_continuation_signal") == "SIGINT") is (mode != "pause-term"),
                "Stock interruption lacks exact terminal settlement/signal witness")
    if mode in ("adaptive-select", "pause-yes"):
        require(len(commands) == 2 and len(selectors_seen) == 1 and len(choices) == 1 and
                terminals[0]["sequence"] < commands[1]["sequence"] < selectors_seen[0]["sequence"] < choices[0]["sequence"],
                "Independent structured selector did not follow settled first provider")
        require(selectors_seen[0]["payload"]["source"] == "lsblk-json" and
                choices[0]["payload"]["path"] == "/dev/fixture-select" and choices[0]["payload"]["requires_fresh_discovery"] is True,
                "Selector did not bind its own independent fixture row")
    else:
        require(not choices and not selectors_seen and len(commands) == 1, "Stopped/failing provider gained target selection")
    if mode in ("stock-failure", "stock-deadline"):
        p = terminals[0]["payload"]
        require(p["actor_state"] == "terminated" and p["timed_out"] is (mode == "stock-deadline") and
                (p["timed_out"] or p["returncode"] == 7), "Stock failure/timeout receipt misclassified")
        require(any(r["kind"] == "inventory.kernel" and r["sequence"] > terminals[0]["sequence"] and
                    r["payload"]["status"] == "completed" for r in rows), "Kernel fallback before actual stock settlement")
    if mode in ("pause-default", "pause-yes", "pause-eof"):
        decisions = [r for r in rows if r["kind"] == "dialogue.presented" and r["payload"]["label"] == "Continue to independent target selection"]
        require(len(decisions) == 1 and decisions[0]["payload"]["default"] == "no" and decisions[0]["sequence"] > terminals[0]["sequence"],
                "Continuation was not a fresh No-default decision after settlement")
        decision_id = decisions[0]["payload"]["decision_id"]
        resolved = [r for r in rows if r["kind"] == "dialogue.resolved" and r["payload"]["decision_id"] == decision_id]
        require(len(resolved) == 1, "Continuation decision missing or repeated")
        if mode == "pause-eof":
            require(resolved[0]["payload"]["disposition"] == "end-of-input" and not admissions, "EOF permitted continuation")
        else:
            expected = "yes" if mode == "pause-yes" else "no"
            require(len(admissions) == 1 and resolved[0]["payload"]["canonical"] == expected and
                    admissions[0]["sequence"] > resolved[0]["sequence"] and admissions[0]["payload"]["choice"] == expected and
                    admissions[0]["payload"]["next"] == ("independent-selection" if expected == "yes" else "stop") and
                    admissions[0]["payload"]["authorization"] is False, "Continuation decision not faithfully retained")
            if expected == "yes":
                require(commands[1]["sequence"] > admissions[0]["sequence"], "Independent selection preceded explicit continuation")
    elif mode in ("pause-term", "receipt-unresolved"):
        require(not admissions and not any(r["kind"] == "dialogue.presented" for r in rows), "Unresolved custody offered a continuation")


def verify_review_events(name, rows, require):
    """Require actual receipt semantics in addition to screenshot wording."""
    if name not in REVIEW_RULES:
        return
    require(rows and [row["sequence"] for row in rows] == list(range(1, len(rows) + 1)) and
            all(row["payload"].get("authorization") is not True for row in rows), "Fixture review event order/authority")
    commands = [row for row in rows if row["kind"] == "command.start"]
    terminals = [row for row in rows if row["kind"] == "command.terminal"]
    require(commands and len(commands) == len(terminals) and
            {r["command_id"] for r in commands} == {r["command_id"] for r in terminals}, "Fixture review command witness missing")
    for row in commands:
        value = row["payload"]
        args = value["argv"]
        action = Path(args[0]).name
        if value["simulated"] is not True:
            require(name.startswith("review-stable-") and Path(args[0]).parent.name.startswith("disktest-selector-fixture-") and
                    action == "lsblk" and args[1:5] == ["--bytes", "--json", "--paths", "--output"],
                    "Fixture review attempted an unscoped actual executable")
        else:
            allowed = (action == "lsblk" and args[1:5] == ["--bytes", "--json", "--paths", "--output"] or
                       action == "blockdev" and args[1:4] == ["--getss", "--getpbsz", "--getsize64"] or
                       action == "wipefs" and args[1:3] == ["--no-act", "--json"] or
                       action == "smartctl" and args[1:3] == ["--json=o", "-x"] or
                       action == "sg_requests" and args[1:3] == ["--hex", "--maxlen=252"] or
                       action == "fio" and args[1:] == ["--version"] or
                       action == "fuser")
            require(allowed, "Fixture review attempted an operation outside read-only observations")
    choices = [row["payload"] for row in rows if row["kind"] == "selector.choice"]
    if name.startswith("review-stable-"):
        snapshots = [row["payload"] for row in rows if row["kind"] == "selector.snapshot"]
        require(len(snapshots) == 1 and snapshots[0]["rows"] == 0 and snapshots[0]["status"] == (
            "observed" if name == "review-stable-empty" else "unavailable") and len(choices) == 1 and
            choices[0]["path"] == "/dev/disk/by-id/FIXTURE-SNA" and choices[0]["source"] == "direct-reference" and
            choices[0]["requires_fresh_discovery"] is True, "Refused/empty list did not permit independently reviewed direct reference")
    elif name == "review-stale-retry":
        rejected = [row["payload"] for row in rows if row["kind"] == "target.selection_rejected"]
        presented = [row["payload"] for row in rows if row["kind"] == "dialogue.presented" and row["payload"]["label"] == "Device"]
        require(len(rejected) == 2 and "row changed (serial)" in rejected[0]["reason"] and
                "Simulation accepts only" in rejected[1]["reason"] and len(presented) >= 5 and
                all(row["default"] == "" for row in presented[:-1]) and presented[-1]["default"] == "/dev/sdz",
                "Rejected/stale target became a default, fresh valid draft was lost, or rejection cause was missing")
    elif name == "review-change-target":
        closed = [row for row in rows if row["kind"] == "target.closed"]
        layout_rows = [row for row in rows if row["kind"] == "target.layout_review"]
        require(len(closed) == 1 and closed[0]["payload"]["qualification_started"] is False and
                len(layout_rows) >= 2 and layout_rows[0]["target_epoch"] != layout_rows[-1]["target_epoch"] and
                choices[0]["path"] == "/dev/sdz" and choices[-1]["path"] == "/dev/sdy" and
                not any(row["kind"] in ("stage.start", "coverage.accepted") for row in rows),
                "Distinct target did not acquire a fresh review-only epoch")
    else:
        layout_rows = [row["payload"] for row in rows if row["kind"] == "target.layout_review"]
        require(len(layout_rows) == 1, "Missing exact typed layout/usage review")
        observed = layout_rows[0]
        expected = {"review-layout-signature": ("inactive", "detected", True), "review-layout-unknown": ("inactive", "unknown", False),
                    "review-layout-unrecognized": ("inactive", "unrecognized", True), "review-system-root": ("active", "unrecognized", False),
                    "review-swap": ("active", "detected", False), "review-active-member": ("active", "detected", False),
                    "review-namespace-unknown": ("unknown", "unrecognized", False)}
        if name in expected:
            require((observed["usage_state"], observed["layout"]["state"], observed["planned_mutation"]) == expected[name],
                    "Typed usage/layout/effect evidence disagrees with the reviewed scope")
        else:
            require(observed["planned_mutation"] is False, "Restricted fixture review acquired a planned mutation")
        if name.startswith("review-health-gap-"):
            transitions = [row["payload"] for row in rows if row["kind"] == "recovery.transition"]
            states = [step["state"] for step in transitions]
            if name == "review-health-gap-recheck":
                require(states == ["proposed", "accepted", "reserved", "attempted"],
                        "Read-only recheck acceptance evidence changed")
            else:
                require(states == ["proposed", "not-admitted"]
                        and transitions[0].get("route_id")
                        and transitions[0]["route_id"] == transitions[1].get("route_id")
                        and all(step.get("route") == "setup-investigation" for step in transitions)
                        and transitions[1].get("reason_code") == "disabled",
                        "Read-only recheck lacks a matching disabled-route refusal")


def verify_delivered_provider_events(rows, require, native_auto=False):
    witnesses = [row["payload"] for row in rows if row["kind"] == "fixture.delivery.archive"]
    require(len(witnesses) == 1 and witnesses[0]["ordinary_account"] is True and
            witnesses[0]["physical_target_operations"] == 0 and witnesses[0]["target_authority"] is False and
            len(witnesses[0]["archive_sha256"]) == 64 and len(witnesses[0]["runtime_tree_sha256"]) == 64 and
            len(witnesses[0]["build_commit"]) == 40, "Delivered portable fixture archive binding is missing")
    requests = [row["payload"] for row in rows if row["kind"] == "inventory.request"]
    listing = [row for row in rows if row["kind"] == "inventory.terminal"]
    selectors_seen = [row for row in rows if row["kind"] == "inventory.selector"]
    commands = [row for row in rows if row["kind"] == "command.start"]
    require(len(requests) == 1 and requests[0]["requested"] == "auto" and requests[0]["effective"] == ("stock" if native_auto else "adaptive") and
            len(commands) == 2 and len(listing) == 1 and len(selectors_seen) == 1 and
            listing[0]["sequence"] < commands[1]["sequence"] < selectors_seen[0]["sequence"] and
            (Path(commands[0]["payload"]["argv"][0]).name == "lsblk" and "--output" in commands[0]["payload"]["argv"]
                and "--json" not in commands[0]["payload"]["argv"] if native_auto else
                commands[0]["payload"]["argv"] == ["lsblk-auto"]) and
            Path(commands[1]["payload"]["argv"][0]).parent.name.startswith("disktest-delivered-fixture-") and
            selectors_seen[0]["payload"]["source"] == "lsblk-json" and selectors_seen[0]["payload"]["rows"] == 1,
            "Delivered entry did not use auto provider then independent structured selector")
    dialogs = [row for row in rows if row["kind"] == "dialogue.presented"]
    submitted = [row for row in rows if row["kind"] == "message" and isinstance(row["payload"].get("dialogue"),dict)]
    resolved = [row for row in rows if row["kind"] == "dialogue.resolved"]
    finished = [row for row in rows if row["kind"] == "invocation.finish"]
    # A navigation action is now itself canonically closed before opening the
    # nested confirmation. Do not treat the parent q as an accepted target or
    # filter out the navigation event merely to recover the old count.
    diagnostic = ("Delivered fixture decision witness mismatch: presented=" + repr([r["payload"] for r in dialogs]) +
                  "; submitted=" + repr([r["payload"]["dialogue"] for r in submitted]) +
                  "; resolved=" + repr([r["payload"] for r in resolved]) +
                  "; invocation=" + repr([r["payload"] for r in finished]))
    require(len(dialogs) == len(submitted) == len(resolved) == 2 and len(finished) == 1 and
            not any(row["kind"] in ("selector.choice","target.context") for row in rows), diagnostic)
    device, quit_dialog = (r["payload"] for r in dialogs)
    require([(item["label"],item["default"],item["quit_confirmation"],item["attempt"]) for item in (device,quit_dialog)] ==
            [("Device","",False,1),("Quit this run?","no",True,1)] and device["escape"] == "back" and
            quit_dialog["escape"] == "no" and [item["key"] for item in quit_dialog["actions"]] == ["yes","no"] and
            isinstance(device["decision_id"],str) and device["decision_id"] and
            isinstance(quit_dialog["decision_id"],str) and quit_dialog["decision_id"] and
            device["decision_id"] != quit_dialog["decision_id"], diagnostic)
    for index,(label,default,answer,canonical,disposition) in enumerate((
            ("Device","","q","quit-confirmation","navigation"),
            ("Quit this run?","no","yes","yes","accepted"))):
        entry = submitted[index]["payload"]["dialogue"]
        closure = resolved[index]["payload"]
        identity = dialogs[index]["payload"]["decision_id"]
        require(entry["decision_id"] == closure["decision_id"] == identity and entry["attempt"] == closure["attempt"] == 1 and
                entry["label"] == label and entry["default"] == default and entry["submitted"] == answer and
                entry["entered_default"] is False and closure["canonical"] == canonical and
                closure["disposition"] == disposition, diagnostic)
    require(selectors_seen[0]["sequence"] < dialogs[0]["sequence"] < submitted[0]["sequence"] < resolved[0]["sequence"] <
            dialogs[1]["sequence"] < submitted[1]["sequence"] < resolved[1]["sequence"] < finished[0]["sequence"] and
            finished[0]["payload"]["exit_before_delivery"] == 130, diagnostic)


def run_delivered_inventory_fixture(argv, *, cwd, env):
    """Real PTY for both input and visible output; Quit only before selection."""
    import errno
    master, slave = pty.openpty()
    process = None
    mux = selectors.DefaultSelector()
    output, error = bytearray(), bytearray()
    sent_quit = sent_confirm = False
    started = time.monotonic()
    try:
        process = subprocess.Popen([str(value) for value in argv], stdin=slave, stdout=slave,
                                   stderr=subprocess.PIPE, cwd=str(cwd), env=env)
        os.close(slave)
        slave = None
        for fd, target in ((master,output),(process.stderr,error)):
            os.set_blocking(fd if isinstance(fd,int) else fd.fileno(), False)
            mux.register(fd,selectors.EVENT_READ,target)
        while mux.get_map() or process.poll() is None:
            if time.monotonic()-started > 20:
                raise RuntimeError("Actual delivered fixture PTY did not settle")
            for key,_events in mux.select(.02):
                try:
                    part = os.read(key.fd,65536)
                except OSError as exc:
                    if key.fd != master or exc.errno != errno.EIO:
                        raise
                    part = b""
                if not part:
                    mux.unregister(key.fileobj)
                else:
                    key.data.extend(part)
            if not sent_quit and b"Device:" in output:
                os.write(master,b"q\n")
                sent_quit=True
            if sent_quit and not sent_confirm and b"Quit this run?" in output:
                os.write(master,b"yes\n")
                sent_confirm=True
            if len(output)+len(error)>1024*1024:
                raise RuntimeError("Delivered fixture PTY output exceeded bound")
        if not sent_quit or not sent_confirm:
            raise RuntimeError("Delivered fixture did not reach actual independent selector/quit confirmation:\n"
                               + bytes(output[-4000:]).decode("utf-8", "replace") + "\n"
                               + bytes(error[-3000:]).decode("utf-8", "replace"))
        return subprocess.CompletedProcess(argv,process.wait(),bytes(output),bytes(error))
    finally:
        mux.close()
        if process is not None:
            if process.poll() is None:
                process.terminate();process.wait(timeout=8)
            process.stderr.close()
        if slave is not None:
            os.close(slave)
        os.close(master)
