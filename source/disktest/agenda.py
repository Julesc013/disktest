"""List authorised work in dependency order, including independent follow-up.

These generators never launch, settle, debit, advance time or set a grade.
Session owns state and selects the first eligible action using retry deadlines.
"""
from .model import Action
from .procedure import EXTENDED_SELF_TEST, FIRMWARE, SHORT_SELF_TEST


def work(session):
    done = session.proofs
    if session.effect_conflict:
        yield Action("reconcile", "contradictory effect evidence", session.effect_conflict)
        return
    if session.lost and session.actor_settled:
        if session.possible:
            yield Action("reconcile", "settle possible effects on the original binding", session.possible)
        else:
            yield Action("approve", "new binding needs a fresh preview and approval")
        return
    if session.lost:
        yield (Action("reconcile", "return observed, renew custody and approval")
               if session.returned else Action("identify", "look for original binding"))
        return
    if session.possible:
        yield Action("reconcile", "prove the worker settled and inspect possible changes",
                     session.possible)
        return
    if not session.approved:
        if session.stop is not None:
            yield Action("review", "no work was authorised")
        else:
            yield Action("approve", "review current plan")
        return
    if session.stop is not None:
        if session.probe:
            yield session.probe
        else:
            yield from closing(session, manual=True)
        return
    if session.baseline is None:
        yield Action("baseline", "health before any change")
        return
    if session.probe:
        yield session.probe
        return
    if (SHORT_SELF_TEST in session.plan.procedure.required and SHORT_SELF_TEST not in session.diagnostics
            and SHORT_SELF_TEST not in session.skipped):
        yield Action(SHORT_SELF_TEST, "ordered short firmware diagnostic")
        return
    if "label" in session.plan.procedure.required:
        if "label" not in done:
            if ("label" not in session.skipped
                    and session.plan.procedure.route("label", session.unavailable) is not None):
                yield Action("label", "approved scratch exercise")
                return
        else:
            if "activity" not in done:
                yield Action("activity", "exclude conflicting actor")
                return
            if "health" not in done:
                yield Action("health", "check after label")
    if session.unresolved_path and not session.path_exhausted:
        yield Action("path", "correlate non-medium change")
    if not _extended_ready(session):
        yield from _surface_and_close(session)
        return

    # Give ready surface work its normal priority. If the selector skips
    # it or defers it to a later deadline, an independent ordered test
    # precedes monitoring and final observations, even with coverage gaps.
    for action in _surface_and_close(session):
        if action.method in ("verify", "post", "review", "monitor", "discard"):
            break
        yield action
    yield Action(EXTENDED_SELF_TEST, "ordered firmware diagnostic")


def _extended_ready(session):
    """Admission, baseline, stop and actor checks precede this decision."""
    if (not session.plan.requires_self_test or EXTENDED_SELF_TEST in session.diagnostics
            or EXTENDED_SELF_TEST in session.skipped):
        return False
    if "label" in session.proofs and "clear" not in session.proofs:
        return False
    media = session.surface
    return ("flush" not in media.samples.values()
            and not next(media.pending_persistence(), None))


def _surface_and_close(session):
    done, media = session.proofs, session.surface
    if media.proof == "written" and media.samples:
        samples = media.sample_work(skip=session.skipped)
        first = next(samples, None)
        if first:
            yield first
            yield from samples
            return
    if media.unsettled():
        # A pending sample must settle before another local mutation.
        if any(stage != "write" and stage not in session.skipped for stage in media.samples.values()):
            yield from media.sample_work(skip=session.skipped)
            return
        diagnose = None
        monitoring = False
        for span in media.spans():
            if media.incidents.get(span, 0) > 1 and span in media.samples:
                yield from media.sample_work(only=span, skip=session.skipped)
                continue
            if media.proof == "written" and span[0] in media.deferred:
                if media.retry_budget <= 0:
                    monitoring = True
                    continue
                # Only the funded prefix is eligible. Settlement rotates any
                # unpaid suffix like the remainder of a shorter checkpoint.
                lo, hi = span
                span = lo, min(hi, lo + media.retry_budget)
            action = Action(session.plan.surface, "missing surface coverage", span)
            yield action
            retry = session.backoff.get(session._key(action))
            if action.method == "zero" and retry and not retry.absent and diagnose is None:
                # Prefer doing other useful work first. A diagnostic should
                # only revisit the disputed region, even at the end of a disk.
                lo, hi = span
                if session.transfer_blocks is not None:
                    hi = min(hi, lo + session.transfer_blocks)
                diagnose = lo, hi
        if diagnose and "read" not in done:
            yield Action("read", "diagnose unavailable zero", diagnose)
        if monitoring:
            # An exhausted allowance cannot earn credit for the gap. Do
            # persist each settled extent before entering quiet observation.
            if media.frontier == media.whole[1]:
                for span in media.pending_persistence():
                    yield Action("flush", "persist settled write before monitoring", span)
                    return
            yield Action("monitor", "recheck health while retry write scope is exhausted")
        if session.plan.surface == "read" and "read" in session.skipped:
            # The independent sample must follow scratch cleanup. Do not
            # take a wear snapshot that the sample would invalidate.
            if "label" in done and "clear" not in done:
                yield Action("clear", "reconcile temporary label")
            else:
                yield from _follow_up(session, pending=False)
        elif session.plan.surface == "read" and media.frontier == media.whole[1]:
            # The forward sweep has reached the end, with at least one
            # outstanding gap. Only independent, already-read extents qualify.
            yield from _follow_up(session, pending=True)
        return
    finish = media.finish_sweep()
    if finish:
        if finish.method != "readback":
            yield finish
            return
        # Give a new discrepancy its immediate independent reread. Once
        # deferred, readback competes with the other safe observations.
        concern = session.concerns.get("comparison")
        gap = media.disputed_readback if concern else None
        if gap and finish.span[0] == gap[0] and (media.challenge is None or concern.count > 1):
            # Returning to a known discrepancy after the unaffected suffix.
            # Only an outstanding funded correction can settle it. Another
            # ordinary read or a fresh health summary cannot. Transport
            # errors alone never create a comparison concern.
            yield from closing(session, manual=True)
        elif concern and concern.first_ticket == session.sequence:
            yield finish
            yield from closing(session, pending=True)
        else:
            yield from closing(session, pending=True, alongside=finish)
        return
    if "label" in done and "clear" not in done:
        yield Action("clear", "reconcile temporary label")
        return
    yield from _follow_up(session, pending=False)
    # A settled disagreement is a grading gap. It is no longer an active
    # operation, so an independent ordered firmware test can still run.
    settled_dispute = media.disputed_samples and not media.samples and not media.incidents
    if any(media.missing()) and not settled_dispute:
        if media.budget_short():
            yield from closing(session, pending=True)
        elif session.skipped or media.disputed_samples:
            yield from closing(session, manual=True)
        return
    if session.discard_completed and "discard" not in done:
        yield from closing(session, manual=True)
        return
    if ("discard" in session.plan.procedure.required and "discard" not in done and "wear" in done
            and all(name in done for name in session.plan.procedure.required if name in FIRMWARE)
            and not session.failures and not session.concerns and not session.unresolved_path
            and all(row[2].disposition == "recovered" for row in session.incidents.values())
            and ("label" not in session.plan.procedure.required or "health" in done)):
        yield Action("discard", "approved final discard", media.whole)
        return
    # These historical contradictions cannot be removed by another final
    # summary. Collect the real final observations before returning review.
    fixed_gap = any(reason in session.concerns for reason in (
        "pre-baseline-change", "counter-regression", "wear-regression", "wear-source-changed",
        "incomparable-path-evidence", "native-warning", "uncertain-health"))
    # Only new approval can repeat an inconclusive, positively idle test.
    # The procedure still owes cleanup and a fresh final observation.
    inconclusive = any(name not in done and name not in session.failures for name in session.diagnostics)
    yield from closing(session, manual=bool(settled_dispute or session.path_exhausted or fixed_gap or inconclusive))


def _media_alert(session):
    return max((session.concerns[name].first_ticket for name in ("media-growth", "pending-defects")
                if name in session.concerns), default=None)


def closing(session, *, manual=False, pending=False, alongside=None):
    done = session.proofs
    stopping = session.stop is not None
    # A separate Skip or another reason for review cannot suppress a
    # confirming observation. Explicit End still controls closeout. Only
    # attribution can clear the concern after that observation.
    alert = _media_alert(session)
    confirm = alert is not None and not stopping and done.get("post", 0) <= alert
    if alert is not None and not confirm and not pending:
        manual = True
    if manual:
        for span in session.surface.pending_persistence():
            if ("flush",span) in session.ended_gaps:
                continue
            yield Action("flush", "persist settled write before review", span)
            return
        for span, stage in session.surface.samples.items():
            if stage == "flush" and ("flush",span) not in session.ended_gaps:
                yield Action("flush", "persist settled sample before review", span)
                return
        if "label" in done and "clear" not in done:
            if "activity" not in done:
                yield Action("activity", "observe ownership before cleanup")
            else:
                yield Action("clear", "reconcile temporary label")
            return
    # Only these closeout observations can trade places. A late callback
    # must not let a layout retry starve fresh health or an explicit End.
    # Session still checks the route, deadline and authorisation at dispatch.
    checks = [alongside] if alongside else []
    if "verify" not in done and not (stopping and ("verify", None) in session.backoff):
        checks.append(Action("verify", "verify blank layout and geometry"))
    closing_gap = stopping and (("post",None) in session.ended_gaps or
                                session.end_without_post and "post" in session.blocked_routes())
    # A fresh health summary cannot disprove an attributed rejection.
    # Discard is deliberately withheld on failure. Preserve earlier SSD
    # warnings in the report even after a conclusive wear or spare rejection.
    if (not manual and not pending and not checks and not confirm and session.failures
            and session._current_post() and not session.blocked_routes()):
        remaining = set(session.decision().missing) - {"discard"}
        if "life" in session.failures or "spare" in session.failures:
            remaining.discard("early-wear")
        # A later health page cannot supply a deliberately skipped step.
        # Keep those gaps in the assessment and allow review of the FAIL.
        remaining.difference_update(session.skipped.intersection(FIRMWARE | {"wear"}))
        if "label" in session.skipped:
            remaining.discard("scratch layout")
        if session.skipped.intersection(("label","health")):
            remaining.discard("setup health")
        if not remaining:
            yield Action("review", "review confirmed failure and outstanding work")
            return
    if not closing_gap and (confirm or not session._current_post()
                            or (not (manual or pending) and (session.failures or session.concerns))):
        checks.append(Action("post", "fresh final health"))
    elif (manual and (stopping or not session.blocked_routes())) or (not pending and session.decision().complete):
        reason = ("review media alert, need attributed defect and stability evidence"
                  if alert is not None else "review settled evidence and outstanding work")
        checks.append(Action("review", reason))

    def priority(action):
        retry = session.backoff.get(session._key(action))
        return (True, retry.due) if retry else (False, 0)

    yield from sorted(checks, key=priority)


def _follow_up(session, *, pending):
    media = session.surface
    if "label" not in session.proofs or "clear" in session.proofs:
        for action in media.sample_work(skip=session.skipped):
            if not pending or media.coverage.covers("read", *action.span):
                yield action
    if "wear" in session.plan.procedure.required and "wear" not in session.proofs:
        yield Action("wear", "check endurance and reliability")
    for span, due in media.stability.items():
        if due is not None and (not pending or media.coverage.covers("read", *span)):
            yield Action("stability", "later read of repaired range", span, due)
