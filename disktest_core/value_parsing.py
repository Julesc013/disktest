"""Exact value parsing and bounded strict JSON."""
import argparse
import json
import math
from pathlib import Path

from . import constants


def read_text(path, default=""):
    try:
        return Path(path).read_text().strip()
    except (OSError, UnicodeError):
        return default


def int_value(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def exact_int(value):
    """Accept a JSON integer without float/bool/string coercion."""
    return value if type(value) is int and value >= 0 else None


def bounded_json_text(text):
    """Bound container depth before decoding, including incomplete documents.

    Parser recursion limits vary by interpreter and are not an evidence limit.
    Strings and escapes cannot add nesting. Stop at the first closed root so
    concatenated fio snapshots are checked once each; the decoder still owns
    syntax and trailing-data validation.
    """
    if isinstance(text, (bytes, bytearray)):
        text = text.decode(json.detect_encoding(text), 'surrogatepass')
    elif not isinstance(text, str):
        raise TypeError('JSON input must be str, bytes or bytearray')
    depth = 0
    quoted = escaped = False
    for char in text:
        if quoted:
            if escaped:
                escaped = False
            elif char == '\\':
                escaped = True
            elif char == '"':
                quoted = False
        elif char == '"':
            quoted = True
        elif char in '[{':
            depth += 1
            if depth > constants.MAX_JSON_NESTING:
                raise ValueError('JSON exceeds the maximum nesting depth of %d' % constants.MAX_JSON_NESTING)
        elif char in ']}':
            depth -= 1
            if depth <= 0:
                break
    return text


def strict_json_loads(text):
    """Reject excessive depth, duplicate fields and nonfinite JSON numbers."""
    text = bounded_json_text(text)
    def unique_object(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError("Duplicate JSON object key: " + key)
            obj[key] = value
        return obj
    def forbidden_constant(value):
        raise ValueError("Nonfinite JSON constant: " + value)
    def finite_float(value):
        number = float(value)
        if not math.isfinite(number):
            raise ValueError("Nonfinite JSON number: " + value)
        return number
    return json.loads(text, object_pairs_hook=unique_object, parse_constant=forbidden_constant,
                      parse_float=finite_float)


def finite_number(value, allow_zero=True):
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        raise argparse.ArgumentTypeError("Enter a finite number of seconds/degrees")
    if not math.isfinite(result) or result < 0 or (not allow_zero and result == 0):
        raise argparse.ArgumentTypeError("Value must be finite and %s" % ("nonnegative" if allow_zero else "positive"))
    return result


def parse_selftest_timeout(value):
    return 0.0 if isinstance(value, str) and value.strip().lower() == "auto" else finite_number(value, False)


def parse_temperature_limit(value):
    text = str(value).strip().lower()
    if text == "auto":
        return None
    if text in ("off", "none"):
        return 0.0
    return finite_number(text, False)
