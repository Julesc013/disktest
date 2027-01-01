"""Independent audit of the trusted test guest. Do not replay archived commands."""
import collections
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile


def counters(path):
    """Linux reads, sectors read, writes, sectors written, discards and sectors discarded."""
    return {parts[0]: [int(parts[i+1]) for i in (0, 2, 4, 6, 11, 13)]
            for parts in map(str.split, path.read_text().splitlines())}


def consume(fixture, serial, device):
    assert fixture["media_included"] is False and fixture["media"] == "zero-filled"
    assert fixture["serial"] == serial and fixture["endpoint"] == device
    size, sector = 256 << 20, 512
    if serial.startswith("LAB-SCSI"):
        if serial.endswith("0"):
            size = 4 << 40
        if serial.endswith("1"):
            sector = 4096
    if serial.startswith("LAB-NVME"):
        sector = 4096
        assert list(fixture["namespaces"]) == [serial.split("-")[-1]]
    if serial.isdigit():
        size, sector = 8 << 20, 4096
    geometry = fixture["geometry"]
    assert (geometry["size_bytes"], geometry["logical_sector_bytes"]) == (size, sector)
    # A consumer needs only the exported geometry and a sparse regular file.
    with tempfile.TemporaryFile() as f:
        f.truncate(geometry["size_bytes"])
        for offset in (0, size-sector):
            assert os.pread(f.fileno(), sector, offset) == bytes(sector)
        assert os.pread(f.fileno(), sector, size) == b""


def read_archive(path, row):
    assert hashlib.sha256(path.read_bytes()).hexdigest() == row["sha256"]
    raw = subprocess.check_output(["zstd", "-qdc", path])
    with tarfile.open(fileobj=io.BytesIO(raw)) as tf:
        members = [m for m in tf if m.isfile()]
        data = {m.name.partition("/")[2]: tf.extractfile(m).read() for m in members}
        assert len(data) == len(members)
    manifest = json.loads(data.pop("manifest.json"))
    assert manifest["files"] == {n: hashlib.sha256(b).hexdigest() for n, b in data.items()}
    return manifest, data


def concurrency(events):
    active, peak = collections.Counter(), collections.Counter()
    for _, change, route in sorted(events):
        for key in ["all", route]:
            active[key] += change
            peak[key] = max(peak[key], active[key])
            assert 0 <= active[key] <= {"all": 8, "archive": 2}.get(key, 1)
    assert not any(active.values())
    return peak


def audit(directory):
    console = (directory/"console.log").read_text()
    sha = re.search(r"([0-9a-f]{64})  /disktwin.py", console)[1]
    start = float(re.search(r"^START ([.0-9]+)", console, re.M)[1])
    duration = round(float(re.search(r"^END ([.0-9]+)", console, re.M)[1]) - start, 2)
    assert "RESULT 0" in console and "END_GUEST" in console and 0 < duration < 300
    output = directory/"out"
    before = counters(output/"before")
    assert len(before) == 20 and before == counters(output/"after")
    index = json.loads(next(output.glob("DiskTwin-*.json")).read_bytes())
    assert len(index["targets"]) == 20 and len(list(output.glob("*.tar.zst"))) == 20
    expected = {line.split()[0]: line.split()[-1] for line in console.splitlines()
                if re.match("^/dev/[^ ]+ disk ", line)}
    tally, family, failures = collections.Counter(), collections.Counter(), collections.Counter()
    verified, gaps, cache, events = [], [], set(), []
    primary = native = 0
    transcript = (output/"messages").read_text(errors="replace")
    assert "\x1b" not in transcript and transcript.count("] VERIFIED ") == 20
    for row in index["targets"]:
        device = row["device"]
        serial = expected[device]
        assert row["code"] == 0 and row["integrity"] == "verified" and row["serial"] == serial, row
        assert row["sha256"] in transcript
        manifest, data = read_archive(output/row["basename"], row)
        assert manifest["serial"] == serial
        fixture = json.loads(data["fixture.json"])
        consume(fixture, serial, device)
        labels = {p["label"]: p for p in manifest["probes"]}
        if not serial.startswith("LAB-USB"):
            smart = labels["smart/basic-json"]
            assert smart["argv"][1:] == ["-a", "-j", device]
            assert json.loads(data[smart["stdout"]])["smartctl"]["exit_status"] == smart["returncode"]
            primary += 1
        if serial.startswith("LAB-NVME"):
            for key, size in (("id-ctrl",4096), ("smart-log",512), ("id-ns-"+serial.split("-")[-1],4096)):
                probe = labels["nvme/"+key+"-raw"]
                assert probe["status"] == "ok" and len(data[probe["stdout"]]) == size, probe
            native += 1
        chain = []
        for p in manifest["probes"]:
            for k in ("stdout", "stderr"):
                assert len(data[p[k]]) == p[k + "_bytes"]
            msg = data[p["stdout"]] + b"\n" + data[p["stderr"]]
            invalid = (br"unknown option|unrecognized option|invalid argument to -|invalid output format|"
                       br"^usage: sg_|block device isn.t allowed|unexpected argument")
            assert not re.search(invalid, msg, re.I | re.M), (p["label"], msg[:200])
            assert p["status"] in ("ok", "nonzero"), p
            if serial.startswith("LAB-USB"):
                assert not p["label"].startswith(("scsi/vpd", "smart/sat", "scsi/capacity", "ata/"))
            if p.get("shared"):
                key = p["monotonic"], p["label"]
                if key in cache:
                    continue
                cache.add(key)
            elif not p.get("offline"):
                chain.append(p)
            tally[p["status"]] += 1
            family[p["label"].partition("/")[0]] += 1
            if p["status"] != "ok":
                failures[p["argv"][0], p["returncode"]] += 1
        for p in chain + row["packaging"]:
            events.extend([(p["monotonic"], 1, p["route"]), (p["monotonic"]+p["seconds"], -1, p["route"])])
        for a, b in zip(chain, chain[1:]):
            gaps.append(b["monotonic"] - a["monotonic"] - a["seconds"])
        verified.append((serial, fixture["smart_passed"], len(data)))
    assert len({sn for sn, _, _ in verified}) == 20 and min(gaps) >= 1
    assert primary == 16 and native == 3
    peak = concurrency(events)
    summary = dict(primary_smart_json=primary, native_nvme=native, sha256=sha, elapsed_cli=duration, index_elapsed=index["seconds"], status=tally,
                   by_family=family, unique_shared=len(cache), minimum_gap=min(gaps),
                   peak_devices_and_pack=peak["all"], peak_archive=peak["archive"],
                   peak_per_route=max(v for k, v in peak.items() if k not in ("all", "archive")),
                   verified=len(verified), health_available=sum(type(p) is bool for _, p, _ in verified),
                   unchanged_counter_sets=len(before), payload_files=sum(n for _, _, n in verified),
                   archive_bytes=sum(p.stat().st_size for p in output.glob("*.tar.zst")),
                   resources=json.loads((output/"resources.json").read_bytes()))
    print("Guest audit", json.dumps(summary))
    print(failures)
    (directory/"audit.json").write_text(json.dumps(summary, indent=2) + "\n")


if __name__ == "__main__":
    audit(Path(sys.argv[1]))
