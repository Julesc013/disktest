"""The direct path asks for one device, observes it and offers one Start."""
import argparse
from dataclasses import asdict, replace
import os
import shutil
import signal
import sys

from . import VERSION, device, health, media, picker, policy, procedure
from .command import Commands, SYSTEM_PATH
from .model import Order, TargetRequest, Unsafe
from .output import Output, size


def arguments(argv):
    parser = argparse.ArgumentParser(prog="disktest", description="Inspect or qualify one Linux disk.",
                                     epilog="Software maintenance is separate. Use disktest setup --help.")
    parser.add_argument("name", nargs="?")
    parser.add_argument("--device")
    parser.add_argument("--inspect", action="store_true", help="collect information only")
    parser.add_argument("--log-dir", help="private log directory outside the disk under test")
    parser.add_argument("--mode", choices=("read", "zero"),
                        help="both procedures include destructive verification")
    parser.add_argument("--version", action="version", version="DiskTest " + VERSION)
    args = parser.parse_args(argv)
    if args.name is not None and args.device is not None:
        parser.error("Supply one device")
    return args


def read_target(argv, log=None):
    args = arguments(argv) if isinstance(argv, (list, tuple)) else argv
    name = args.device if args.device is not None else args.name
    if name is None:
        selected = picker.choose(log, args.inspect)
        if selected.reference.strip():
            return selected
        raise Unsafe("No device selected")
    if not name.strip():
        raise Unsafe("No device selected")
    return TargetRequest(name.strip(), args.inspect)


def yes(answer):
    return answer.lower() in ("yes", "y")


def read_order(disk, mode, log):
    ref = log.ask("Quality Order > ")
    if not ref:
        raise Unsafe("An order reference is required")
    brand = log.ask("Order brand > ")
    if not brand:
        raise Unsafe("An order brand is required")
    if not mode:
        mode = {"SSD": "read", "HDD": "zero"}.get(disk.medium)
    if not mode:
        mode = log.ask("Unknown medium — choose read or zero (both erase data) > ").lower()
    save = yes(log.ask("Save human log [y/N] > "))
    log.save_requested = save
    return Order(ref, brand, mode, save)


def review(plan, log):
    disk = plan.device
    ident = plan.initial_health.unit_serial or disk.serial or disk.stable_id or disk.dev_id
    label = f"{disk.path}  {ident}"
    log.heading("Review and Start")
    log.field("Order", f"{plan.order.reference}   {plan.order.brand}")
    log.field("ERASE", f"{label}   {disk.model or ''}   {disk.capacity_bytes:,} bytes", "warn")
    for mount in plan.use.mounts:
        log.field("Unmount", mount.path)
    log.say(f"  Sample     Write, flush and compare bytes [{plan.sample[0]:,}, {plan.sample[1]:,})")
    if plan.layout:
        log.say("  Layout     Replace table and both ends with a temporary GPT")
        log.say("             Clear and use bytes [1,048,576, 68,157,440) for one ext4 partition")
        log.say("             Write 1 MiB, flush, remount, compare, remove filesystem and GPT")
    else:
        log.say("  Layout     Too small for a temporary partition. No filesystem exercise.")
    action = "Read" if plan.order.mode == "read" else "Write zeros and flush"
    log.say(f"  Long       {action}   {disk.capacity_bytes:,} bytes")
    log.say("  Retry      Resume known gaps only. Ctrl+C opens status and controls.")
    log.say("  Finish     Final health and assessment. No sanitisation claim.")
    mounts = ", ".join(str(m.path) for m in plan.use.mounts)
    release = f"Unmount {mounts} and " if mounts else ""
    while True:
        answer = log.ask(f"{release}ERASE {label}? Start [y/N]   E to edit   C Change drive > ").lower()
        if answer in ("e", "edit"):
            return "edit"
        if answer in ("a", "another", "c", "change"):
            return "another"
        if yes(answer):
            return plan
        if answer in ("", "n", "no"):
            return None
        log.say("  Choose Yes, No, Edit or Another.", "warn")


def missing_tools(disk, use):
    helpers = ["dd"]
    if disk.capacity_bytes >= policy.LAYOUT_MIN:
        helpers.extend(("mount", "umount", "mkfs.ext4", "blkid"))
    elif use.mounts:
        helpers.append("umount")
    return [name for name in helpers if not shutil.which(name, path=SYSTEM_PATH)]


def intake(req, args, commands):
    log = commands.log
    disk = device.resolve(req.reference)
    if req.observed is not None and req.observed != disk:
        raise Unsafe("Selected device changed. Refresh and check the identity again.")
    log.selected = True
    use = device.inspect_use(disk)
    log.attach(use.backing_ids if not use.system_ids or args.log_dir else ())
    log.say(f"Session   {log.root}")
    log.heading("Inspection")
    log.field("Device", f"{disk.path}   {disk.model or 'Unknown'}   {disk.serial or ''}")
    log.field("Capacity", f"{size(disk.capacity_bytes)}   {disk.logical_bytes} B sectors")
    log.field("Medium", disk.medium or "Unknown")
    if disk.stable_id:
        log.field("Stable ID", disk.stable_id)
    log.field("Mounted", ", ".join(str(m.path) for m in use.mounts) or "None observed")
    log.record("inspection", device=asdict(disk), use=asdict(use))
    baseline = health.observe(disk, "initial", 0, commands)
    log.observed(baseline)
    log.field("Attachment", baseline.attachment or "Unknown")
    log.field("Protocol", baseline.protocol or "Unknown")
    if "health identity mismatch" in baseline.gaps:
        raise Unsafe("Resolve the conflicting health identity before testing")
    rules = policy.device_rules(disk, use)
    for rule in rules:
        log.say("  " + rule.reason, "warn")
    if rules:
        log.say("Inspection only — " + rules[0].reason)
        return 0 if policy.protected(use) or req.inspect_only else 2
    missing = missing_tools(disk, use)
    if missing:
        log.say("  Required tools missing before Start — " + ", ".join(missing), "warn")
    if req.inspect_only:
        if not missing:
            log.say("  Required tools found. Order rules and exclusive access still need checking.")
        if not baseline.fields:
            log.say("  A test would require approval to continue without health.", "warn")
        if os.geteuid() != 0:
            log.say("  Physical work requires administrator access.")
        else:
            try:
                device.check_writers(use.backing_ids)
            except (OSError, Unsafe, ValueError) as exc:
                log.say(f"  Writer check blocked — {exc}", "warn")
            else:
                log.say("  No competing local writer observed. Access will be rechecked at Start.")
        log.say("Inspection only — no changes requested")
        return 0
    if os.geteuid() != 0:
        log.say("  Physical work requires administrator access. Use --inspect for information only.", "warn")
        return 2
    if missing:
        return 2
    helper = shutil.which("dd", path=SYSTEM_PATH)
    probe = commands.run((helper or "dd", *media.dd_options(0), "if=/dev/zero", "of=/dev/null"), timeout=5)
    if probe.code or probe.timed_out or probe.helper_error:
        log.say("  GNU dd capability check failed before Start. Check the installed coreutils.", "warn")
        return 2
    while True:
        order = read_order(disk, args.mode, log)
        restrictions = policy.check_intake(disk, use, order)
        if restrictions:
            for rule in restrictions:
                log.say(f"  {rule.code}   {rule.reason}", "warn")
            override = all(rule.overridable for rule in restrictions)
            options = "Edit, C Change drive, " + ("override, " if override else "")
            answer = log.ask(options + "or Stop [stop] > ").lower()
            if answer in ("e", "edit"):
                continue
            if answer in ("a", "another", "c", "change"):
                return "another"
            if answer != "override" or not override:
                return 2
            note = log.ask("Override reason > ")
            if not note:
                return 2
            order = replace(order, exceptions=tuple(rule.code for rule in restrictions))
            log.record("override", order=order, reason=note)
        if not baseline.fields:
            if not yes(log.ask("Continue without usable health [y/N] > ")):
                return 2
            order = replace(order, continued_without_health=True)
        proposed = policy.resolve_order(disk, use, baseline, order)
        plan = review(proposed, log)
        if plan == "edit":
            continue
        if plan == "another":
            return plan
        log.enable_log(order.save_log)
        if plan is None:
            log.say("Declined. No device changes.")
            return 2
        if log.delivery_failed:
            raise Unsafe("Review or transcript unavailable. Start approval cancelled.")
        break
    log.record("approved", capacity=disk.capacity_bytes, mode=order.mode, device=str(disk.path), generation=disk.generation,
               mount_ids=[m.mount_id for m in use.mounts], sample=plan.sample,
               layout=plan.layout, without_health=order.continued_without_health)
    log.require_debug()
    with commands.controls():
        commands.begin("Prepare device", f"{disk.path}   No test data written")
        with device.prepare(plan, commands) as target:
            result = procedure.execute(plan, target, commands)
    log.say("  Drive        " + (result.grade or "Insufficient evidence"),
            "ok" if result.grade == "PASS" else "warn")
    for message in result.reasons:
        log.say("  " + message, "warn")
    log.say("  Order        " + ("Complete" if result.complete else "Incomplete"))
    if commands.end and sys.stdin.isatty():
        log.ask("End assessment retained. Enter to close > ")
    return result.code


def main(argv):
    args = arguments(argv)
    while True:
        try:
            log = Output(args.log_dir, defer=True)
        except OSError as exc:
            print(f"Cannot open diagnostic log — {exc}", file=sys.stderr)
            return 2
        result = 2
        try:
            log.say("DiskTest " + VERSION, "title")
            result = intake(read_target(args, log), args, Commands(log))
        except (OSError, Unsafe, ValueError, EOFError, KeyboardInterrupt) as exc:
            log.record("stopped", error=repr(exc))
            log.say(f"Stopped — {str(exc) or type(exc).__name__}", "error")
            result = 2
        finally:
            # Repeated Ctrl+C must not interrupt closing the only copy of the evidence.
            old = signal.signal(signal.SIGINT, signal.SIG_IGN)
            try:
                if log.root is None:
                    if not args.log_dir and not log.selected:
                        try:
                            log.attach(())
                            log.say(f"Session   {log.root}")
                        except OSError as exc:
                            log.say(f"Could not save startup diagnostics — {exc}", "warn")
                    else:
                        log.say("Log storage could not be confirmed. Startup diagnostics unavailable.", "warn")
                log.close(result)
            finally:
                signal.signal(signal.SIGINT, old)
        if result != "another":
            return result if not log.delivery_failed else 2
        args.name = args.device = None
