"""Independent B08 metadata experiment. No arguments or device discovery."""

import hashlib
import json
from pathlib import Path
import struct
import subprocess
import tempfile
import uuid
import zlib


SECTOR = 512  # This fixture exercises one logical sector size only.
SECTORS = 65536
ENTRY_COUNT = 128
ENTRY_BYTES = 128
ARRAY_SIZE = ENTRY_COUNT * ENTRY_BYTES
SECOND_ARRAY = SECTORS - 1 - ARRAY_SIZE // SECTOR
LINUX_DATA = uuid.UUID("0fc63daf-8483-4772-8e79-3d69d8477de4").bytes_le


def build(path, parts):
    """Create one synthetic 32 MiB regular file inside a private directory."""
    entries = bytearray(ARRAY_SIZE)
    struct.pack_into("<16s16sQQQ", entries, 0, LINUX_DATA, uuid.UUID(int=2).bytes_le,
                     2048, 8191, 0)
    with path.open("xb") as stream:
        stream.truncate(SECTOR * SECTORS)
        if "mbr" in parts:
            stream.seek(446)
            stream.write(struct.pack("<B3sB3sII", 0, bytes(3), 0xee, bytes(3), 1, SECTORS - 1))
            stream.seek(510)
            stream.write(b"\x55\xaa")
        for name, lba, peer, array in (
            ("primary", 1, SECTORS - 1, 2),
            ("backup", SECTORS - 1, 1, SECOND_ARRAY),
        ):
            if name in parts:
                header = bytearray(struct.pack(
                    "<8sIIIIQQQQ16sQIII", b"EFI PART", 0x10000, 92, 0, 0, lba, peer,
                    34, SECOND_ARRAY - 1, uuid.UUID(int=1).bytes_le, array,
                    ENTRY_COUNT, ENTRY_BYTES, zlib.crc32(entries)
                ))
                struct.pack_into("<I", header, 16, zlib.crc32(header))
                stream.seek(lba * SECTOR)
                stream.write(header)
            if name in parts or "arrays" in parts:
                stream.seek(array * SECTOR)
                stream.write(entries)


def digest(path):
    checksum = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            checksum.update(chunk)
    return checksum.digest()


def observe():
    with tempfile.TemporaryDirectory() as temp:
        for state in ("mbr primary backup", "mbr backup", "backup", "arrays", "mbr", ""):
            path = Path(temp) / (state.replace(" ", "_") or "blank")
            build(path, state.split())
            if not path.is_file() or path.is_symlink():
                raise ValueError("Expected a private regular file")
            before = digest(path)
            result = subprocess.run(
                ["wipefs", "--no-act", "--json", "--output", "OFFSET,TYPE", str(path)],
                capture_output=True, check=True, text=True, timeout=5,
            )
            if before != digest(path):
                raise AssertionError("Inspection modified the synthetic image")
            rows = json.loads(result.stdout)["signatures"]
            signatures = [(x["offset"], x["type"]) for x in rows]
            with path.open("rb") as stream:
                stream.seek((SECTORS - 1) * SECTOR)
                backup = stream.read(8) == b"EFI PART"
                stream.seek(SECOND_ARRAY * SECTOR)
                array = stream.read(16) == LINUX_DATA
            print(state or "blank", signatures, "backup", backup, "array", array)


if __name__ == "__main__":
    observe()
