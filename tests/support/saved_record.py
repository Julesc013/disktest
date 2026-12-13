"""Shared saved record fixtures. Test cases own the expected outcomes."""
import hashlib
import json


def encode_record(record):
    canonical = json.dumps(record, sort_keys=True, separators=(",", ":"),
                           ensure_ascii=True, allow_nan=False).encode("ascii")
    return json.dumps({"record": record, "sha256": hashlib.sha256(canonical).hexdigest()},
                      sort_keys=True, ensure_ascii=True).encode("ascii")
