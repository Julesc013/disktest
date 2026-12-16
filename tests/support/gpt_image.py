"""Disposable paired GPT bytes. Callers own fault injection and assertions."""
import struct
import tempfile
import uuid
import zlib


def image(size, sector, child=None, *, partition_id=bytes(range(16))):
    """An independently constructed conventional paired GPT in a sparse file."""
    file = tempfile.TemporaryFile()
    file.truncate(size)
    end = size // sector - 1
    mbr = bytearray(sector)
    mbr[450] = 238
    mbr[510:512] = b"\x55\xaa"
    struct.pack_into("<II", mbr, 454, 1, min(end, 0xffffffff))
    file.write(mbr)
    entries = bytearray(16384)
    if child:
        start, length = child
        entries[:16] = uuid.UUID("0fc63daf-8483-4772-8e79-3d69d8477de4").bytes_le
        entries[16:32] = partition_id
        struct.pack_into("<QQ", entries, 32, start // sector, (start + length) // sector - 1)
        entries[56:70] = "primary".encode("utf-16le")
    count = len(entries) // sector
    for here, alt, table in [(1, end, 2), (end, 1, end-count)]:
        header = bytearray(sector)
        struct.pack_into("<8sIIIIQQQQ16sQIII", header, 0, b"EFI PART", 65536, 92, 0, 0,
                         here, alt, 2+count, end-count-1, b"G"*16, table, 128, 128, zlib.crc32(entries))
        struct.pack_into("<I", header, 16, zlib.crc32(header[:92]))
        file.seek(here * sector)
        file.write(header)
        file.seek(table * sector)
        file.write(entries)
    file.flush()
    return file
