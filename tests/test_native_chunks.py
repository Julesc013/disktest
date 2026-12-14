"""Raw and compressed command output share exact byte counts and replay."""
import base64
import hashlib
from pathlib import Path
import sys
import unittest
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from qualify_linux import verified_chunk
from disktest import events, native_data


class NativeChunks(unittest.TestCase):
    def test_native_capture_is_reversible_at_chunk_boundaries(self):
        for tool in ("smartctl", "fio", "lsblk", "tool"):
            rows = []
            stream = events.EventStream(rows.append)
            key = "sample"
            raw = (b'{"example":"repeated health value"}\n' * 4000) + b'\xff'
            stream.start_command(key, [tool, "--json=o"])
            stream.native_bytes(key, "stdout", raw)
            stream.close_stream(key, "stdout")
            stream.close_stream(key, "stderr")
            stream.finish_command(key, {"status": 0, "actor_state": "terminated"})
            chunks = [r.as_dict()["payload"] for r in rows if r.kind == "command.output"]
            self.assertEqual([r["offset"] for r in chunks], [0, 65536, 131072])
            self.assertEqual(chunks[0]["encoding"], "base64" if tool == "tool" else "zlib+base64")
            for decoder in (native_data.decode, verified_chunk):
                self.assertEqual(b"".join(map(decoder, chunks)), raw)
            closing = next(r.as_dict()["payload"] for r in rows if r.kind == "command.stream_close")
            self.assertEqual(closing["sha256"], hashlib.sha256(raw).hexdigest())

    def test_bounded_decoders_reject_trailing_truncated_or_oversized_data(self):
        for decoder in (native_data.decode, verified_chunk):
            for binary, size in ((zlib.compress(b"x"*65537), 65536), (zlib.compress(b"a")+b"x", 1),
                                 (zlib.compress(b"ab")[:-1], 2), (b"invalid", 5),
                                 (zlib.compress(b"a"), 2), (zlib.compress(b"a"), True)):
                with self.assertRaises(ValueError):
                    decoder({"encoding": "zlib+base64", "data": base64.b64encode(binary).decode(), "bytes": size})
            with self.assertRaises(ValueError):
                decoder({"encoding": "unknown", "data": "", "bytes": 0})
