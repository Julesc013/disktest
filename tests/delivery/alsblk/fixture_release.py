"""Construct a different local version without hard-coding the candidate version."""
import re


def synthetic(data, version="9.0.0", extra=b""):
    declaration = ('VERSION = "' + version + '"').encode()
    result, count = re.subn(rb'^VERSION = "[^"\n]+"$', lambda _: declaration + extra, data, flags=re.M)
    if count != 1 or result == data:
        raise ValueError("expected exactly one changed release declaration")
    return result
