"""Check strace syscall names. BLKDISCARDZEROES only queries a capability."""
import re

FORBIDDEN = re.compile(r"\b(?:sync|syncfs)\(|\b(?:BLKDISCARD|BLKSECDISCARD|FITRIM|AF_INET6?)\b")


def check(text):
    if "execve(" not in text or "ioctl(" not in text:
        raise RuntimeError("Missing syscall observations")
    for line in text.splitlines():
        if FORBIDDEN.search(line):
            raise RuntimeError(f"Unscoped operation: {line[:256]}")


def check_resume(traces, device, total, boundary):
    """One process must rewind, measure, return at that boundary and reach EOF."""
    if not 0 < boundary < total:
        raise RuntimeError("First attempt did not stop inside the disk")
    seek = re.compile(r"lseek\((\d+)<" + re.escape(device) +
                      r">, (\d+), SEEK_(SET|CUR)\)\s+= (\d+)")
    expected = [(0, "SET", 0), (0, "CUR", boundary),
                (boundary, "SET", boundary), (0, "CUR", total)]
    seen = []
    for trace in traces:
        by_fd = {}
        for fd, amount, whence, result in seek.findall(trace):
            by_fd.setdefault(fd, []).append((int(amount), whence, int(result)))
        seen.extend(by_fd.values())
    if seen.count(expected) != 1:
        raise RuntimeError(f"Missing contiguous seeks on {device}. Expected {expected}, saw {seen}")
