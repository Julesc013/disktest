"""Check the scheduler against independent order and proof rules, without launching any work.

Run with python3 -I -S -B tools/verify/procedure.py from a checkout. The masks
are synthetic combinations of success and absence, not executable drive plans.
"""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "source"))
from disktest import completion_checks, models, operation_catalog, pending_work, runtime_errors


# Spell out the reference here. If production order drifts, fail the check.
ORDER = "baseline short prepare front filesystem teardown zero compare tail read long discard post remove".split()
REQUIRES = {"front": ("prepare",), "filesystem": ("prepare",), "teardown": ("prepare",),
            "compare": ("zero",), "discard": ("front", "tail", "read")}
MUTATIONS = set("prepare front filesystem teardown zero tail discard remove".split())


def require(condition, *context):
    if not condition:
        raise ValueError(context)


def main():
    require(list(operation_catalog.OPERATION_BY_KEY) == ORDER, "Unexpected catalogue")
    rows = {}
    for index, key in enumerate(ORDER):
        after = tuple(ORDER[:index - (key == "filesystem")])
        requires = REQUIRES.get(key, ())
        spec = operation_catalog.OPERATION_BY_KEY[key]
        require(spec.dependencies == requires and operation_catalog.SETTLE_AFTER[key] == after, key, "dependencies")
        rows[key] = models.Step(key, key, mutation=key in MUTATIONS, depends_on=requires, after=after)
    steps = list(rows.values())[::-1]
    counts = {"attempt": 0, "blocked": 0, "assess": 0, "rejected_false_proposals": 0}
    for mask in range(1 << len(ORDER)):
        done, proof = set(), set()
        for index, key in enumerate(ORDER):
            current = "post" in proof
            ok = all(k in proof for k in REQUIRES.get(key, ())) and (key != "remove" or current)
            expected = "attempt" if ok else "blocked"
            decision = pending_work.select(steps, done, proof, post_current=current)
            require((decision.action, decision.key) == (expected, key), mask, key, decision)
            completion_checks.verify_selection(decision, rows[key], rows, done, proof, None, current)
            counts[expected] += 1
            if not ok:
                try:
                    completion_checks.verify_selection(pending_work.Decision("attempt", key), rows[key],
                                                       rows, done, proof, None, current)
                except runtime_errors.SupervisionError:
                    counts["rejected_false_proposals"] += 1
                else:
                    raise ValueError(("unproved attempt accepted", mask, key))
            elif mask & (1 << index):
                proof.add(key)
            done.add(key)
        require(pending_work.select(steps, done, proof).action == "assess", mask, "no terminal assessment")
        counts["assess"] += 1
    for index in range(len(ORDER) + 1):
        done = set(ORDER[:index])
        for options, expected in (({"active": True}, "settle"), ({"fence": "lost target"}, "prohibited")):
            require(pending_work.select(steps, done, done, **options).action == expected, index, expected)
        observation = pending_work.select(steps, done, done, observe_only=True)
        require(observation.action == "assess" if "post" in done else
                (observation.action, observation.key) == ("attempt", "post"), index, observation)
        limited = pending_work.select(steps, done, done, cleanup_only=True)
        require(limited.action != "attempt" or limited.key in ("teardown", "post"), index, limited)
    print(json.dumps(dict(masks=1 << len(ORDER), keys=len(ORDER), control_boundaries=len(ORDER) + 1, **counts)))


if __name__ == "__main__":
    main()
