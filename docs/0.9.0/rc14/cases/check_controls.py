"""A04/A09/A14/A22/A24/A28. External control traces, independent of session code.

Each triple carries a stimulus, the required observable response, and its only
permitted new effect. A dash forbids new effects, even if a worker is still alive.
The returned drive has lost sample credit. The new approval explicitly
funds its sample. The historical zero-first row is preserved in REVIEW.md.
Times are virtual. The driver must map actual launches and receipts independently.
"""
from itertools import zip_longest


START = (("approved-zero-0:32", "running-ticket-1", "zero-0:32"),)
PANEL = START + (("interrupt", "pause-requested-1", "-"),
                 ("interrupt", "same-panel-1", "-"))
END = PANEL + (("end-now", "draining-1", "-"),)
LOST = START + (("connection-uncertain", "observe-custody", "-"),
                ("old-instance-gone", "authority-revoked", "-"))
CASES = {
    "pause": PANEL + (("pause-observed", "paused-1", "-"),
                      ("resume", "same-ticket-1", "-"),
                      ("settled-complete", "persistence-required", "barrier-0:32")),
    "finish": PANEL + (("finish-unit", "finish-bound-to-1", "-"),
                       ("end-now", "draining-1", "-"),
                       ("stale-finish", "draining-1", "-"),
                       ("settled-prefix-0:12", "settle-prefix", "barrier-0:12"),
                       ("persisted", "inspect-layout", "-"),
                       ("blank", "fresh-post", "-"),
                       ("healthy", "review-missing-12:32", "-")),
    "finish-idle": (("finish-before-any-launch", "review-missing-0:32", "-"),),
    "end-uncertain": END + (("signal-ack", "draining-1", "-"),
                            ("elapsed-14h", "still-observing-1", "-"),
                            ("old-actor-exit", "inspect-possible-0:32", "-"),
                            ("insufficient-evidence", "review-no-grade", "-")),
    "late": END + (("settled-complete", "persistence-required", "barrier-0:32"),
                   ("duplicate-completion", "ignore-duplicate", "-"),
                   ("barrier-unknown", "reconcile-barrier", "-"),
                   ("interrupted", "review-uncertain-persistence", "-")),
    "skip": (("skip-ordered-zero-before-launch", "operator-suppressed", "-"),
             ("elapsed-14h", "review-missing-0:32", "-"),
             ("retry-skipped", "review-delta", "-"),
             ("approve-current-delta", "running-new-ticket", "zero-0:32")),
    "stale-approval": (("change-read-to-verify", "revised-preview", "-"),
                       ("old-enter", "revised-preview", "-"),
                       ("expiry", "refresh-identity-and-use", "-"),
                       ("fresh-approval", "running-new-ticket", "pattern-0:32")),
    "slow-path": START + (("single-probe-timeout", "observe-custody", "-"),
                          ("same-live-actor-and-binding", "running-ticket-1", "-"),
                          ("settled-complete", "persistence-required", "barrier-0:32")),
    "replaced": LOST + (("same-name-other-device", "observe-only", "-"),
                        ("same-serial-other-wwn", "observe-only", "-"),
                        ("original-returns-actor-active", "draining-1", "-"),
                        ("actor-settled", "reconcile-original", "-"),
                        ("proved-absent", "fresh-preview", "-"),
                        ("renewed-approval", "running-new-ticket", "write-0:1")),
    "logging": (("intent-sync-failed", "recover-off-target-store", "-"),
                ("optional-file-also-lost", "recover-off-target-store", "-"),
                ("durable-intent-and-fresh-binding", "running-ticket-1", "zero-0:32"),
                ("receipt-lost", "inspect-possible-0:32", "-")),
    "established-fail": START + (("attributed-nonrecoverable-fault", "show-fail", "-"),
                                 ("end-now", "draining-1", "-"),
                                 ("actor-settled", "preserve-diagnostic-evidence", "-"),
                                 ("later-healthy-summary", "review-fail", "-")),
    "reopen": (("review-failed-method", "review-original-record", "-"),
               ("retry-failed", "review-delta", "-"),
               ("decline-expanded-scope", "review-original-record", "-"),
               ("exit", "closed", "-"),
               ("new-process", "no-authority-or-credit", "-")),
}


def compare(name, observed):
    for index, (expected, seen) in enumerate(zip_longest(CASES[name], observed)):
        if expected != seen:
            raise ValueError((name, index, expected, seen))


def audit():
    count = 0
    for name, rows in CASES.items():
        compare(name, rows)
        for i, (event, response, effect) in enumerate(rows):
            for changed in (rows[:i] + rows[i+1:],
                            rows[:i] + ((event, "wrong-response", effect),) + rows[i+1:],
                            rows[:i] + ((event, response, "unapproved-effect"),) + rows[i+1:]):
                try:
                    compare(name, changed)
                except ValueError as err:
                    if err.args[0][1] != i:
                        raise AssertionError("missed first divergence")
                    count += 1
                else:
                    raise AssertionError("accepted altered trace")
    print(len(CASES), "control traces,", sum(map(len, CASES.values())), "rows,",
          count, "deliberate changes rejected. Design only.")


if __name__ == "__main__":
    audit()
