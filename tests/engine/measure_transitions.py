"""A01–A23. Replay fictional orders or mutate only a temporary source copy."""
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory


def traces():
    from tests.engine.bench import Bench, HDD, SSD, ORDER, Report, GOOD
    for target in (HDD, SSD):
        for width in (1, 7, 16, 32):
            for mode in ("read", "write", "verify"):
                for disturbance in ("ordinary", "late", "lost", "unavailable", "changed", "fault"):
                    b = Bench(target)
                    b.layout = False
                    b.admit(replace(ORDER, long_step=mode), transfer_blocks=width)
                    if disturbance == "late":
                        b.inject("post", "unknown")
                    elif disturbance == "lost":
                        b.inject("post", "lost")
                    elif disturbance == "unavailable":
                        b.inject("baseline", "unknown")
                    elif disturbance == "changed":
                        b.inject("post", Report(target, "ok", replace(GOOD, media_errors=1)))
                    elif disturbance == "fault":
                        b.inject(b.plan.surface, "fault")
                    for _ in range(256):
                        if b.step() == "review" or b.session.lost or b.session.possible:
                            break
                    else:
                        raise AssertionError((target.media, mode, width, disturbance))
                    decision = b.session.decision()
                    yield [target.media, width, mode, disturbance, b.calls, b.events, decision.grade,
                           sorted(decision.missing), sorted(decision.failures),
                           [b.session.surface.coverage.gaps(k) for k in
                            ("read", "written", "persisted", "compared")]]


def mutations():
    cases = (('facts["written"].add(lo, hi)', 'pass'),
             ('if key != "read" or kind == "reset":', 'if True:'),
             ('("persisted", "compared")', '("written", "compared")'),
             ('facts["compared"].remove(lo, hi)', 'pass'),
             ('if kind == "write":', 'if kind in ("write", "uncertain-write"):'))
    with TemporaryDirectory() as temp:
        folder = Path(temp)
        for name in ("source/disktest", "tests/engine"):
            shutil.copytree(name, folder/name, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy("tests/__init__.py", folder/"tests")
        path = folder/"source/disktest/coverage.py"
        source = path.read_text()
        for pattern, new in (("", ""), *cases):
            if pattern and source.count(pattern) != 1:
                raise ValueError("stale mutation "+pattern)
            path.write_text(source.replace(pattern, new))
            result = subprocess.run([sys.executable, "-B", "-m", "unittest",
                                     "tests.engine.test_range_transitions"], cwd=temp,
                                    text=True, capture_output=True, timeout=60)
            if not pattern:
                if result.returncode:
                    raise RuntimeError(result.stderr)
            elif result.returncode != 1 or "AssertionError:" not in result.stderr or "ERROR:" in result.stderr:
                raise AssertionError((pattern, result.stderr))
            yield [pattern or "control", result.returncode]


if __name__ == "__main__":
    if sys.argv[1:] == ["--mutate"]:
        print(json.dumps(list(mutations())))
    else:
        rows = list(traces())
        print(json.dumps(dict(cases=len(rows), sha256=sha256(json.dumps(rows).encode()).hexdigest(),
                              traces=rows)))
