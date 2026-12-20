"""Historical A01-A04/A07/A13/A16-A24/A28-A29 observation driver.

Run with python3 -IB from a trusted checkout of f82e9306 or 442936fe.
See REVIEW.md. The output describes those inputs, never an acceptance oracle.
The fixture records no user data. Only temporary regular files are created.
"""
import json
import sys
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

if not __debug__ or len(sys.argv) != 1 or not Path("rc14/checks/bench.py").is_file():
    raise SystemExit("Use python3 -IB without arguments at a trusted snapshot root")
sys.path.insert(0, str(Path.cwd()))
from rc14.checks.bench import Bench, HDD, ORDER, RULES, SSD, GOOD, COUNTER, Report
from rc14.controls import Command, ControlRequest, Effect, EffectReceipt
from rc14.evidence import new_journal, replay
from rc14.session import Session
from rc14.policy import plan


def observe_until_review(b, n=22):
    for _ in range(n):
        if b.step() == "review":
            break
    return dict(grade=b.session.decision().grade, missing=b.session.decision().missing,
                bench_steps=b.events[6:], seconds=b.now)


def dispatch(b):
    s = b.session
    ticket = s.launch(s.choose(b.now), b.target, b.now)
    b.events.append(ticket.action.method)
    return ticket


def attach(b, journal):
    b.session = Session(b.plan, journal=journal, session_id="review")
    b.session.approve(b.plan)


def control(s, cmd, method=None):
    view = s.control_status()
    assert s.control(ControlRequest(view.revision, view.ticket, cmd, method))


def journal_case(variation):
    with TemporaryDirectory() as folder, new_journal(Path(folder)) as journal:
        b = Bench()
        b.admit()
        attach(b, journal)
        s = b.session
        b.expect("baseline write flush compare")
        ticket = dispatch(b)
        if variation in ("direct", "reconciled"):
            # The worker really applied the whole principal write in the toy bench.
            report = b.perform(ticket.action)
            s.settle(ticket, report if variation == "direct" else Report(HDD, "unknown"), 0)
            if variation == "reconciled":
                assert s.resolve_effect(EffectReceipt(ticket, HDD, True, Effect.COMPLETE, "separate witness"))
        else:
            s.settle(ticket, Report(HDD, "unknown"), 0)
            assert s.resolve_effect(EffectReceipt(ticket, HDD, True, Effect.ABSENT, "verified empty"))
        try:
            result = observe_until_review(b)
        except ValueError as exc:
            result = dict(refusal=str(exc), choice=s.choose(b.now).method, active=bool(s.active))
        records = replay(Path(folder), s.journal_witness).synced
        result["settlements"] = [(r.intent.method, r.effect) for r in records if hasattr(r, "effect")]
        return result


def stale_post(retry):
    b = Bench()
    b.admit(replace(ORDER, long_step="verify"))
    if retry:
        b.inject("readback", "busy")
    result = observe_until_review(b)
    result["tickets"] = {k: b.session.proofs.get(k) for k in ("readback", "post")}
    return result


def zero_hole(fault):
    b = Bench()
    b.admit()
    if fault:
        b.inject("zero", Report(HDD, "fault", hole=(7, 8)))
    result = observe_until_review(b)
    result.update(writes=b.spans("zero"), stability=b.spans("stability"))
    return result


def sample_delay(retry):
    b = Bench(SSD)
    b.admit(replace(ORDER, discard=True))
    if retry:
        b.inject("compare", "busy")
    return observe_until_review(b)


def stuck_path():
    b = Bench(SSD)
    b.admit()
    b.inject("baseline", Report(SSD, "ok", GOOD))
    b.health = COUNTER
    b.inject("path", *(["unknown"] * 850))
    times = []
    for _ in range(4000):
        if b.session.choose(b.now).method == "path":
            times.append(b.now)
        if b.step() == "review":
            break
    n = sum(t < 14*3600 for t in times)
    return dict(grade=b.session.decision().grade, before_14h=n, first=times[:10],
                last=times[-1], when_12_synchronised=12*n,
                read=b.spans("read"), write=b.spans("write"))


def remap_witnesses():
    from rc14.checks.test_assessment import GOOD as series, INCIDENT, counts, surface, assess_remap
    again = series + (surface(11, 7300, "medium-fault"),)
    transient = series[:4] + (counts(7, 100, pending=1),) + series[4:]
    transient = tuple(replace(x, capture=replace(x.capture, sequence=i, raw_id="input-%d" % i))
                      for i, x in enumerate(transient, 3))
    rows = {"clean": series, "recurrent": again, "post_repair_pending_then_clean": transient,
            "growth": series[:-1] + (counts(10, 7212, remapped=7),)}
    return {k: assess_remap(INCIDENT, v).disposition for k, v in rows.items()}


def returned():
    b = Bench()
    b.admit()
    b.expect("baseline write flush compare")
    s = b.session
    t = dispatch(b)
    s.settle(t, Report(None, "lost"), 0)
    b.events.append("identify")
    live = replace(HDD, instance=3)
    s.settle(s.launch(s.choose(1), live, 1), Report(live, "ok"), 1)
    s.observe_return(live, actor_settled=True)
    s.resolve_effect(EffectReceipt(t, live, True, Effect.ABSENT, "verified absent"))
    p = plan(live, ORDER, RULES)
    s.approve_return(s.preview_return(p), live)
    b.events.append("approve-return")
    # Rebind the external fixture only after explicit approval.
    b.original = b.target = live
    b.now = 1
    result = observe_until_review(b, 10)
    result["sample_allowance"] = s.surface.write_budget
    result["last_reason"] = s.choose(b.now).reason
    return result


def traps():
    from rc14.model import LayoutState, LayoutObservation
    read = replace(ORDER, long_step="read")
    known = plan(HDD, read, RULES, layout=LayoutObservation(HDD, LayoutState.LABELLED))
    b = Bench()
    b.admit(read)
    result = observe_until_review(b, 16)
    result.update(known_label_transfer=bool(known.transfer), unknown_layout_admitted=not b.plan.transfer)
    return result


def order_rules():
    rule = json.loads(RULES)
    rule["transfer"] = []
    return {brand: {"trial": bool(plan(HDD, replace(ORDER, brand=brand), RULES).transfer),
                    "empty_transfer_list": bool(plan(HDD, replace(ORDER, brand=brand), json.dumps(rule)).transfer)}
            for brand in ("SUN", "3PAR", "EMC", "Dell")}


def control_rows():
    from rc14.checks.test_control_traces import CASES, ObservableActor
    traces = {}
    def add(name, actor, limit=None):
        cases = CASES[name][:limit]
        values = actor.trace(x[0] for x in cases)
        assert len(values) == len(cases)
        traces[name] = {"rows": len(cases), "total": len(CASES[name]),
                        "mismatches": [(a, b) for a, b in zip(cases, values) if a != b]}
    for name in ("pause", "slow-path", "end-uncertain", "late", "replaced"):
        add(name, ObservableActor())
    if Path("rc14/checks/test_additional_control_traces.py").exists():
        from rc14.checks.test_additional_control_traces import (
            JournalActor, OperatorActor, failed_review, finish_idle, read_review)
        for name, setup in (("finish", None), ("finish-idle", finish_idle), ("skip", None),
                            ("reopen", failed_review), ("stale-approval", read_review)):
            add(name, OperatorActor(setup))
        with TemporaryDirectory() as a, TemporaryDirectory() as b:
            with new_journal(Path(a)) as first, new_journal(Path(b)) as second:
                add("logging", JournalActor(first, second, Path(a), Path(b)))
        add("established-fail", ObservableActor(), 1)
    return dict(traces=traces, driven=sum(t["rows"] for t in traces.values()),
                total=sum(map(len, CASES.values())))


def new_smart_scope():
    from rc14.model import SelfTestReceipt, SelfTestOutcome
    target = replace(SSD, extended_self_test_supported=True)
    b = Bench(target)
    order = replace(ORDER, long_step="read", extended_self_test=True)
    b.admit(order)
    b.expect("baseline read write flush compare wear")
    s = b.session
    ticket = dispatch(b)
    assert ticket.action.method == "extended-self-test"
    receipt = SelfTestReceipt(ticket, SelfTestOutcome.PASSED)
    s.settle(ticket, Report(target, "ok", self_test=receipt), 1)
    b.now = 1
    b.expect("verify post review")
    control(s, Command.REOPEN)
    changed = plan(target, replace(order, long_step="verify"), RULES)
    s.approve_reopen(s.preview_reopen(changed))
    b.events.append("approve-reopen")
    b.plan = changed
    result = observe_until_review(b, 17)
    result["attempts"] = s.attempts["extended-self-test"]
    result["last_reason"] = s.choose(b.now).reason
    return result


def stale_after_readback(retry):
    b = Bench()
    b.admit(replace(ORDER, long_step="verify"))
    b.expect("baseline write flush compare pattern flush")
    if retry:
        b.inject("readback", "busy")
        b.expect("readback verify post wait")
    b.expect("readback")
    # The health sensor has new evidence, observable only on a fresh query.
    b.health = replace(GOOD, media_errors=1)
    result = observe_until_review(b, 5)
    result["last_post_ticket"] = b.session.proofs.get("post")
    result["last_readback_ticket"] = b.session.proofs.get("readback")
    return result


def size_probe():
    """One intent and one settlement per nominal GiB. Never allocate the described target."""
    from rc14.evidence import JournalFull
    from rc14.records import Intent, Settlement
    n = 14_000_000_000_000
    step = 2**30
    with TemporaryDirectory() as folder, new_journal(Path(folder)) as log:
        last = 0
        for i, lo in enumerate(range(0, n, step), 1):
            record = Intent("review", "a"*64, "b"*64, 1, i, "zero", (lo, min(lo+step, n)))
            try:
                log.intent(record)
            except JournalFull:
                return dict(limit=2**20, completed=i-1, required=(n+step-1)//step, bytes=last)
            last = log.settlement(Settlement(record, "complete", record.span)).end
        return dict(completed=i, required=i, bytes=last)


def repeated_absence():
    b = Bench()
    b.admit()
    b.expect("baseline write flush compare")
    s = b.session
    for i in range(128):
        if s.choose(b.now).method != "zero":
            break
        t = dispatch(b)
        s.settle(t, Report(HDD, "unknown"), b.now)
        s.resolve_effect(EffectReceipt(t, HDD, True, Effect.ABSENT, "no submission %d" % i))
    return dict(at_virtual_second=b.now, dispatched=s.attempts["zero"], next=s.choose(b.now).method,
                grade=s.decision().grade)


def delay_matrix():
    # A busy first readback makes final observations eligible during backoff.
    results = {}
    for step in ("verify", "write"):
        config = json.loads(RULES)
        if step == "write":
            config["profiles"]["hdd"]["readback"] = True
        for blocks in (1, 2, 8, 32):
            for logical in (512, 4096):
                for busy in (0, 1, 2, 4):
                    b = Bench(replace(HDD, blocks=blocks, logical=logical))
                    b.admit(replace(ORDER, long_step=step), json.dumps(config))
                    b.inject("readback", *(["busy"] * busy))
                    outcome = observe_until_review(b, 36)
                    ids = b.session.proofs
                    key = "direct" if not busy else "delayed"
                    count = results.setdefault(key, dict(count=0, earlier_post_pass=0))
                    count["count"] += 1
                    if outcome["grade"] == "PASS" and ids["post"] < ids["readback"]:
                        count["earlier_post_pass"] += 1
    return results


def observations():
    return {"journal": {v: journal_case(v) for v in ("direct", "reconciled", "absent")},
            "post": [stale_post(r) for r in (False, True)],
            "zero": [zero_hole(r) for r in (False, True)],
            "wear": [sample_delay(r) for r in (False, True)],
            "capacity": size_probe(), "absence": repeated_absence(), "matrix": delay_matrix(),
            "timers": stuck_path(), "controls": control_rows(), "remap": remap_witnesses(),
            "policy": order_rules(), "return": returned(), "smart": new_smart_scope(),
            "trap": traps(), "sensor": [stale_after_readback(r) for r in (False, True)]}


if __name__ == "__main__":
    print(json.dumps(observations(), indent=2, sort_keys=True))
