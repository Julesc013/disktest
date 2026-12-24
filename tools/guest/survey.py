"""Live discovery only. Never send commands or approve a test."""
import os
from pathlib import Path
import sys


def main():
    if os.getppid()!=1 or "disktest_guest=1" not in Path("/proc/cmdline").read_text().split():
        raise SystemExit("Requires the disposable DiskTest guest")
    sys.path.insert(0,"/bench/source")
    from disktest.workshop import HOST_RECORDS, Workshop
    from disktest import linux_owner, linux_view
    linux_owner.require_host(Path("/proc"))
    HOST_RECORDS.mkdir(mode=0o700)
    backing = HOST_RECORDS.stat().st_dev
    other, = [p for p in Path("/sys/class/block").glob("sd?") if int((p/"size").read_text())==98304]
    assert backing==Path("/dev",other.name).stat().st_rdev
    print("Evidence on separate ext4 disk",other.name,flush=True)
    nodes = linux_view._devices(Path("/sys"))
    for device,number in sorted(nodes.items()):
        if device.name.startswith("sd") and len(device.name)==3:
            print(device.name,number,linux_view._wwid(device),(device/"device").resolve(),flush=True)
    survey = Workshop(HOST_RECORDS).refresh()
    selected = {r.drive.path for r in survey.rows}
    excluded = dict(survey.excluded)
    print("Nominees",sorted(selected),"excluded",excluded,flush=True)
    assert "mount, records" in excluded["/dev/"+other.name]
    assert selected.isdisjoint(excluded) and selected.union(excluded)=={"/dev/sda","/dev/sdb"}


if __name__=="__main__":
    main()
