#!/usr/bin/env python3
"""Generate deterministic, fictitious RC5 discovery and fio rejection fixtures.

The matrix is a hand-curated contract, not hardware data. No device, command,
network or private log is inspected. Run with --check to detect stale output.
"""
import argparse
import itertools
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "tests/fixtures/rc5/drive_and_fio_matrix.json"


def make_catalog():
    cases = []
    def add(case_id, media, setup, expected, note=""):
        cases.append({"id": case_id, "media": media, "setup": setup,
                      "expected": expected, "note": note})
    for media in ("hdd", "ssd"):
        add("blank-" + media, media, {"kind": "blank"}, "work-eligible",
            "Synthetic unoccupied blank disk; permission still requires the normal approval gates.")
        add("partition-only-" + media, media, {"kind": "empty-partition"}, "work-eligible",
            "No signature or mount: generic erase warning exists; target-specific partition warning remains an RC5 acceptance item.")
        for signature, place in itertools.product(
                ("LVM2_member", "linux_raid_member", "zfs_member", "btrfs", "crypto_LUKS", "BitLocker"),
                ("parent", "child")):
            add("inactive-{}-{}-{}".format(signature.lower(), place, media), media,
                {"kind": "signature", "signature": signature, "place": place}, "read-only",
                "Inactive member is not evidence of a blank disk; original write requirements stay open.")
        for kind in ("mounted-parent", "mounted-child", "other-namespace", "active-swapfile",
                     "mounted-btrfs-member", "fabric-ownership-unknown", "zoned-host-managed",
                     "identity-conflict", "missing-diskseq"):
            add(kind + "-" + media, media, {"kind": kind}, "inventory-only")
        for kind in ("signature-command-failed", "signature-command-missing"):
            add(kind + "-" + media, media, {"kind": kind}, "read-only")
    for name, values in (
            ("logical-mismatch", [4096, 4096, 67108864]),
            ("physical-mismatch", [512, 8192, 67108864]),
            ("capacity-mismatch", [512, 4096, 67109376]),
            ("missing-field", [512, 4096]),
            ("extra-field", [512, 4096, 67108864, 0]),
            ("nonnumeric", ["unknown", 4096, 67108864]),
            ("decimal-string", ["512.0", 4096, 67108864])):
        add("ioctl-" + name, "hdd", {"kind": "ioctl-geometry", "values": values}, "inventory-only")

    prefix = ("fio: pid=12345, err=1/file:engines/io_uring.c:1914, "
              "func=io_queue_init, error=Operation not permitted")
    empty_job = {"error": 1, "read": {"io_bytes": 0, "total_ios": 0},
                 "write": {"io_bytes": 0, "total_ios": 0}}
    json_zero = json.dumps({"jobs": [empty_job]}, sort_keys=True)
    fio = []
    def f(case_id, stdout, stderr, expected, status="enforced", **flags):
        fio.append({"id": case_id, "stdout": stdout, "stderr": stderr,
                    "expected_fallback": expected, "status": status, "flags": flags})
    f("split-stream-zero-work", json_zero, prefix, True)
    f("f19-prefix-zero-work", prefix + "\n" + json_zero, "", True)
    f("f19-prefixed-mixed-media", "Input/output error\n" + prefix + "\n" + json_zero, "", False)
    f("f19-unrecognized-prefix", "partial transfer\n" + prefix + "\n" + json_zero, "", False)
    f("f19-extra-document", prefix + "\n" + json_zero + "\n" + json_zero, "", False)
    f("f19-partial-document", prefix + "\n" + json_zero[:-1], "", False)
    f("f19-contradictory-errno", prefix + "\n" + json_zero.replace('"error": 1', '"error": 5'), "", False)
    f("f19-duplicate-counter", prefix + "\n" + json_zero.replace('"io_bytes": 0', '"io_bytes": 512, "io_bytes": 0', 1), "", False)
    f("f19-nonzero-kbytes", prefix + "\n" + json_zero.replace('"io_bytes": 0', '"io_bytes": 0, "io_kbytes": 1', 1), "", False)
    f("f19-trim-transfer", prefix + "\n" + json.dumps({"jobs": [dict(empty_job, trim={"io_bytes": 512})]}), "", False)
    f("f19-unknown-actor", prefix + "\n" + json_zero, "", False, actor_state="unknown")
    f("f19-progress-omitted", prefix + "\n" + json_zero, "", False, progress_frames_omitted=1)
    f("f19-unobserved-actor", prefix + "\n" + json_zero, "", False, actor_state="unobserved")
    f("f19-unresolved-cleanup", prefix + "\n" + json_zero, "", False, cleanup_causes=[{"cause": "synthetic"}])
    f("f19-stalled", prefix + "\n" + json_zero, "", False, stalled=True)
    f("generic-permission", json_zero, "Permission denied", False)
    f("mixed-media-failure", json_zero, prefix + "\nInput/output error", False)
    f("positive-read-bytes", json.dumps({"jobs": [{"error": 1, "read": {"io_bytes": 512}, "write": {"io_bytes": 0}}]}), prefix, False)
    f("positive-write-bytes", json.dumps({"jobs": [{"error": 1, "read": {"io_bytes": 0}, "write": {"io_bytes": 512}}]}), prefix, False)
    f("missing-read-count", json.dumps({"jobs": [{"error": 1, "read": {}, "write": {"io_bytes": 0}}]}), prefix, False)
    f("multiple-jobs", json.dumps({"jobs": [empty_job, empty_job]}), prefix, False)
    f("malformed-json", '{"jobs": [', prefix, False)
    f("incomplete-interrupted", json_zero, prefix, False, interrupted=True)
    f("incomplete-timeout", json_zero, prefix, False, timed_out=True)
    f("incomplete-truncated", json_zero, prefix, False, truncated=True)
    f("actor-unknown", json_zero, prefix, False, actor_state="unknown")
    f("actor-active", json_zero, prefix, False, actor_state="active")
    f("omitted-progress", json_zero, prefix, False, progress_frames_omitted=1)
    return {"schema": "disktest-rc5-drive-fio-fixtures-v1", "source": "synthetic only",
            "warning": "No block device is opened. These cases are software examples, not physical qualification.",
            "fio_provenance": "F19 prefix reconstructed from the anonymized fio-dev-audit receipt; JSON is fabricated, not captured output.",
            "discovery_cases": cases, "fio_rejection_cases": fio}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    data = json.dumps(make_catalog(), indent=2, sort_keys=True) + "\n"
    if args.check:
        if not OUTPUT.is_file() or OUTPUT.read_text(encoding="utf-8") != data:
            raise SystemExit("Fixture file differs from the curated generator")
        print("RC5 synthetic fixtures are reproducible")
    else:
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        OUTPUT.write_text(data, encoding="utf-8")
        print("Generated", OUTPUT.relative_to(ROOT))


if __name__ == "__main__":
    main()
