"""Show exactly one proposed order. Only approval returns an executable Plan."""
from dataclasses import asdict, replace

from . import policy, terminal
from .output import size, visible

FIELDS = ("reference", "brand", "save_log", "mode", "start")


def scope(plan):
    disk = plan.device
    ident = plan.initial_health.unit_serial or disk.serial or disk.stable_id or disk.dev_id
    target = f"{disk.path}  {ident}"
    mounts = ", ".join(str(m.path) for m in plan.use.mounts)
    return (f"Unmount {mounts} and " if mounts else "") + f"ERASE {target}?"


def rows(plan):
    """The same procedure and obligations for line input, the panel and the log."""
    disk, order = plan.device, plan.order
    yield "", "Review and Start", "title"
    yield "", scope(plan), "warn"
    yield "", f"Device     {disk.model or 'Unknown'}   {size(disk.capacity_bytes)}", ""
    yield "reference", f"Order      {order.reference}", ""
    yield "brand", f"Brand      {order.brand}", ""
    yield "save_log", "Human log  " + ("Save" if order.save_log else "Off"), ""
    yield "", f"Sample     Write, flush and compare bytes [{plan.sample[0]:,}, {plan.sample[1]:,})", ""
    if plan.layout:
        yield "", "Layout     Replace both ends with a temporary GPT", ""
        yield "", "           Clear bytes [1,048,576, 68,157,440) for one ext4 partition", ""
        yield "", "           Write 1 MiB, flush, remount, compare, remove filesystem and GPT", ""
    else:
        yield "", "Layout     Too small for a partition. No filesystem exercise.", ""
    action = "Read" if order.mode == "read" else "Write zeros and flush"
    yield "mode", f"Long       {action}   {size(disk.capacity_bytes)}", "action"
    yield "", "Retry      Resume known gaps only. Ctrl+C opens status and controls.", ""
    yield "", "Finish     Final health and assessment. No sanitisation claim.", ""
    if order.continued_without_health:
        yield "", "Warning    Continuing without usable health", "warn"
    if order.exceptions:
        yield "", "Override   " + ", ".join(order.exceptions), "warn"


def plain(plan, log):
    for _, text, tone in rows(plan):
        log.say("  " + text, tone)
    while True:
        prompt = scope(plan) + " Start [y/N]   E to edit   C Change drive > "
        answer = terminal.fresh_answer(log, prompt).lower()
        if answer in ("e", "edit"):
            return "edit"
        if answer in ("a", "another", "c", "change"):
            return "another"
        if answer in ("y", "yes"):
            return plan
        if answer in ("", "n", "no"):
            return None
        log.say("  Choose Yes, No, Edit or Change drive.", "warn")


def frame(plan, focus, editing, text):
    lines = [("› " + title, "focus") if field == focus else ("  " + title, tone)
             for field, title, tone in rows(plan)]
    if editing:
        lines.append(("  Enter replaces the field   Esc cancels the edit", "dim"))
        lines.append(("  New value > " + text, "action"))
    else:
        lines.append(("  ↑↓ Move   Enter Edit   ←→ Choose   C Change drive   S Start row", "dim"))
        if focus == "start":
            lines.append(("› Start [y/N] > " + text, "focus"))
        else:
            lines.append(("  Start   Return here to confirm", ""))
    return lines


def interactive(plan, panel, log):
    focus, editing, text = "start", False, ""
    while True:
        lines = frame(plan, focus, editing, text)
        if len(lines) > panel.height or any(terminal.cells(visible(s)) > panel.width for s, _ in lines):
            return ("lines", plan)
        panel.paint(lines)
        key = panel.key()
        if key in ("unknown", "paste"):
            text = ""
            continue
        if editing:
            if key == "escape":
                editing, text = False, ""
                continue
            if key != "enter" or not text.strip():
                if key == "backspace":
                    text = text[:-1]
                elif len(key) == 1:
                    text += key
                continue
            change = {focus: text.strip()}
            editing = False
        elif key in ("up", "down") or (not text and key.lower() in ("s", "e")):
            if key in ("up", "down"):
                focus = FIELDS[(FIELDS.index(focus) + (1 if key == "down" else -1)) % len(FIELDS)]
            else:
                focus = "start" if key.lower() == "s" else "reference"
            text = ""
            if focus == "start":
                panel.discard()
            continue
        elif not text and key.lower() in ("c", "a"):
            return "another"
        elif key == "escape":
            return None
        elif focus == "start":
            if key == "enter":
                return plan if text.lower() in ("y", "yes") else None
            if key == "backspace":
                text = text[:-1]
            elif len(key) == 1:
                text += key
            continue
        elif focus in ("reference", "brand"):
            editing = key == "enter"
            continue
        elif key not in ("left", "right", "enter"):
            continue
        elif focus == "mode":
            change = {"mode": "read" if plan.order.mode == "zero" else "zero"}
        else:
            change = {"save_log": not plan.order.save_log}

        text = ""
        revised = replace(plan.order, **change, exceptions=(), continued_without_health=False)
        log.record("revision", previous=asdict(plan.order), revised=asdict(revised))
        log.save_requested = revised.save_log
        if policy.check_intake(plan.device, plan.use, revised) or not plan.initial_health.fields:
            return revised
        plan = policy.resolve_order(plan.device, plan.use, plan.initial_health, revised)


def review(plan, log):
    log.say("")
    if terminal.available(log, columns=76, lines=14):
        try:
            with terminal.Panel(log) as panel:
                decision = interactive(plan, panel, log)
        except terminal.Resize:
            log.say("Terminal resized. Start cancelled.", "warn")
            return None
        if not isinstance(decision, tuple):
            return decision
        _, plan = decision
    return plain(plan, log)
