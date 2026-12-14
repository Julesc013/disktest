"""Lossless, independently decodable native output chunks for Debug JSONL."""
import base64
import zlib

MAX_CHUNK_BYTES = 64 * 1024


def encode(chunk, structured):
    """Compress only when worthwhile. Offsets and hashes always cover raw bytes."""
    if structured and len(chunk) >= 1024:
        packed = zlib.compress(chunk, 1)
        if len(packed) * 4 <= len(chunk) * 3:
            return "zlib+base64", base64.b64encode(packed).decode("ascii")
    return "base64", base64.b64encode(chunk).decode("ascii")


def decode(payload):
    encoding = payload.get("encoding", "base64")
    text = payload["data"]
    if not isinstance(text, str) or len(text) > 4 * ((MAX_CHUNK_BYTES + 2) // 3):
        raise ValueError("Invalid native chunk")
    data = base64.b64decode(text, validate=True)
    if encoding == "zlib+base64":
        size = payload["bytes"]
        if type(size) is not int or not 0 < size <= MAX_CHUNK_BYTES:
            raise ValueError("Invalid native chunk length")
        reader = zlib.decompressobj()
        try:
            data = reader.decompress(data, size + 1)
        except zlib.error as exc:
            raise ValueError("Invalid compressed native bytes") from exc
        if not reader.eof or reader.unused_data or reader.unconsumed_tail:
            raise ValueError("Unexpected compressed native chunk boundary")
    elif encoding != "base64":
        raise ValueError("Unknown native chunk encoding")
    if len(data) > MAX_CHUNK_BYTES or len(data) != payload.get("bytes", len(data)):
        raise ValueError("Native byte count changed")
    return data
