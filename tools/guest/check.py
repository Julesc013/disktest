"""W14-03 · A04/A08. Only run inside the two-disk initramfs."""
import os
from pathlib import Path
import sys


def main():
    if os.getppid() != 1 or "disktest_guest=1" not in Path("/proc/cmdline").read_text().split():
        raise SystemExit("Requires the disposable DiskTest guest")
    sys.path.insert(0, "/bench/source")
    from disktest import device_access
    drives = sorted(Path("/sys/class/block").glob("sd*"))
    assert [p.name for p in drives] == ["sda","sdb"]
    assert sorted(int((d/"size").read_text()) for d in drives) == [65536,98304]
    print("Two virtual disks and SCSI generic nodes present",flush=True)
    root = device_access._root()
    os.close(root)
    device_access._library()
    print("Initial cgroup v2 hierarchy and libbpf available",flush=True)


if __name__ == "__main__":
    main()
