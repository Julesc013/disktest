"""Run at the root of the unmodified RC13 source with PYTHONPATH=source:tests:. python3 -B /path/to/reproduce.py."""
import hashlib
import json
from pathlib import Path

from disktest import text_formatting
from test_rc13_observations import exercise

files = [Path("run.py"), *sorted(p for p in Path("source/disktest").rglob("*") if p.is_file() and "__pycache__" not in p.parts)]
runtime = {"schema": 1, "files": {p.as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in files}}
sha = hashlib.sha256(json.dumps(runtime, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
assert sha == "f6ca21b31de9905a65ad7ba48b4f3beedeb300a19d86a3424751474ce7994462"
print("runtime_tree_sha256", sha)

# These expected observations document RC13, including failures against the intended workshop contract.
cases = [
    ("HPE clean", "hpe-ssd", "read", {}, "pass", True, True),
    ("HPE counter", "hpe-ssd", "read", dict(during="after-gpt-label", fault="non-medium"), "hold", True, False),
    ("HPE prior adverse", "hpe-ssd", "read", dict(first="health"), "fail-drive", True, True),
    ("HPE last adverse", "hpe-ssd", "read", dict(final=("health",)), "fail-drive", False, True),
    ("HPE replaced pre-work", "hpe-ssd", "read", dict(during="Pre-work health recheck", fault="identity"), "stopped-unsafe", False, False),
    ("HPE replaced final", "hpe-ssd", "read", dict(first="health-identity"), "stopped-unsafe", False, True),
    ("HPE blank final", "hpe-ssd", "read", dict(final=("blank",) * 3), "error-incomplete", False, True),
    ("HPE HDD clean", "hpe-hdd", "auto", {}, "pass", True, True),
    ("ATA HDD clean", "sata-hdd", "auto", {}, "pass", True, True),
    ("ATA HDD active", "sata-hdd", "read", dict(during="Pre-work health recheck", fault="active"), "stopped-unsafe", False, False),
]
for name, profile, surface, opts, disposition, post, principal in cases:
    out, flow, offer = exercise(profile=profile, surface=surface, **opts)
    history = flow.runner.history
    activity = any(stage in out.completed for stage in ("zero", "read"))
    label = any("mklabel" in argv for argv in history)
    partition = any("mkpart" in argv for argv in history)
    assert not out.internal_errors
    assert (out.disposition, bool(flow.evidence.current_post()), activity) == (disposition, post, principal)
    assert out.media_failed == (disposition == "fail-drive")
    if name == "HPE counter":
        assert label and not partition and not offer
        counts, = [f["evidence"] for f in out.findings if f["category"] == "scsi-non-medium"]
        assert counts["after"] == counts["before"] + 1
    if name in ("HPE replaced pre-work", "ATA HDD active"):
        assert not (partition or label or out.mutation_attempted)
    if disposition != "pass":
        assert not offer
    print(name, out.disposition, "current_post", bool(flow.evidence.current_post()), "label", label, "partition", partition, "stages", ",".join(out.completed) or "-")

v = dict(label="Read", cycle=3, cycles=6, done=512, total=1024, reported=700, rate=140 * 1024 ** 2, active=610, limit=0)
for blocks in (False, True):
    for width in (56, 57, 58, 59, 79):
        text = text_formatting.surface_progress(v, width, blocks)
        assert text_formatting.display_cells(text) <= width
        assert ("140 MiB/s" in text) == ("ETA" in text) == (width >= 59)
        print(width, text)
