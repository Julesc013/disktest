"""Independent reader for RC3 complete event journals used in regression checks."""
import base64
import zlib
import hashlib
import json


def events(source):
    text = source.read_text() if hasattr(source, "read_text") else source
    return [json.loads(line) for line in text.splitlines()]


def messages(source):
    return "".join(row["payload"]["text"] for row in events(source) if row["kind"] == "message")


def stream_bytes(source, stream="stdout"):
    parts = {}
    for row in events(source):
        payload = row["payload"]
        if row["kind"] not in ("command.output", "command.stream_close") or payload["stream"] != stream:
            continue
        key = row["command_id"]
        data = parts.setdefault(key, bytearray())
        if row["kind"] == "command.output":
            piece = base64.b64decode(payload["data"], validate=True)
            if payload["encoding"] == "zlib+base64":
                reader = zlib.decompressobj()
                piece = reader.decompress(piece, 65537)
                assert reader.eof and not reader.unused_data and len(piece) <= 65536
            if len(data) != payload["offset"] or len(piece) != payload["bytes"]:
                raise AssertionError("Broken journal offset or byte count")
            data.extend(piece)
        elif len(data) != payload["bytes"] or hashlib.sha256(data).hexdigest() != payload["sha256"]:
            raise AssertionError("Closed journal stream differs from reconstructed bytes")
    return b"".join(parts.values())
