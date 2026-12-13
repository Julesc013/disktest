"""Shared frames fixtures. Test cases own the expected outcomes."""
import struct
import zlib


def fixture_png(columns):
    def chunk(kind, data):
        return struct.pack('!I', len(data)) + kind + data + struct.pack('!I', zlib.crc32(kind + data))
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('!IIBBBBB', columns, 40, 8, 0, 0, 0, 0)) +
            chunk(b'IDAT', zlib.compress((b'\0' + b' ' * columns) * 40)) + chunk(b'IEND', b''))
