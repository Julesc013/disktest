"""Check strace syscall names. BLKDISCARDZEROES only queries a capability."""
import re

FORBIDDEN = re.compile(r"\b(?:sync|syncfs)\(|\b(?:BLKDISCARD|BLKSECDISCARD|FITRIM|AF_INET6?)\b")


def check(text):
    if "execve(" not in text or "ioctl(" not in text:
        raise RuntimeError("Missing syscall observations")
    for line in text.splitlines():
        if FORBIDDEN.search(line):
            raise RuntimeError(f"Unscoped operation: {line[:256]}")
