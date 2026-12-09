"""Pure safe text, display width and progress formatting."""
import argparse
import math
import re
import unicodedata

from . import constants


def safe_text(value):
    """Render identifiers without allowing device strings to control a terminal."""
    value = str(value)
    if value.isprintable():
        return value
    return "".join(c if c.isprintable() else "\\x%02x" % ord(c) for c in str(value))


def safe_output(text):
    """Keep line structure while exposing terminal-control bytes as visible escapes."""
    text = str(text)
    if text.replace("\n", "").replace("\t", "").isprintable():
        return text
    def escaped(char):
        value = ord(char)
        if char in "\n\t" or char.isprintable():
            return char
        return ("\\x%02x" if value <= 255 else "\\u%04x" if value <= 65535 else "\\U%08x") % value
    return "".join(escaped(char) for char in str(text))


def size_text(n):
    return "%s B (%.3f GiB)" % (format(int(n), ","), int(n) / constants.GIB)


def parse_size(value):
    if type(value) is int:
        n = value
    else:
        m = re.fullmatch(r"\s*(\d+)\s*(B|KiB|MiB|GiB|TiB)?\s*", str(value), re.I)
        if not m:
            raise argparse.ArgumentTypeError("Use integer bytes or KiB/MiB/GiB/TiB; no fractional sizes")
        # Remove leading decimal zeros, including Unicode decimal digits
        # accepted by the existing grammar. The largest legal byte count
        # has 19 significant digits; avoid interpreter-dependent conversion
        # failures on oversized values or harmless zero padding.
        digits = m.group(1)
        start = 0
        while start < len(digits) and unicodedata.decimal(digits[start]) == 0:
            start += 1
        significant = digits[start:] or "0"
        if len(significant) > 19:
            raise argparse.ArgumentTypeError("Size must be between 1 and 2^63-1 bytes")
        n = int(significant) * {"b": 1, "kib": 1024, "mib": constants.MIB,
                                "gib": constants.GIB, "tib": 1024 ** 4}[(m.group(2) or "b").lower()]
    if n <= 0 or n > 2 ** 63 - 1:
        raise argparse.ArgumentTypeError("Size must be between 1 and 2^63-1 bytes")
    return n


def progress_text(done, total, elapsed=None):
    """Presentation-only average-rate ETA; byte totals remain exact integers."""
    bounded = max(0, min(done, total))
    fraction = bounded / total if total else 0.0
    filled = int(fraction * 24)
    bar = "[" + "#" * filled + "-" * (24 - filled) + "]"
    eta = "unknown"
    if elapsed is not None and elapsed > 0 and done > 0:
        seconds = max(0, int((total - bounded) * elapsed / done))
        eta = "~%02d:%02d:%02d at observed average rate" % (seconds // 3600, seconds // 60 % 60, seconds % 60)
    return "%s %6.2f%% (%s/%s); ETA %s" % (bar, 100 * fraction, done, total, eta)


def display_cells(value):
    """Conservative terminal cells, without a third-party width dependency."""
    value = str(value)
    # Every ASCII code point has exactly one cell under this existing
    # conservative policy. Avoid per-character Unicode database lookups
    # on the overwhelming majority of command and worksheet output.
    if value.isascii():
        return len(value)
    count = 0
    for char in value:
        if unicodedata.combining(char):
            continue
        count += 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1
    return count


def clip_cells(value, width):
    value = str(value)
    if value.isascii() and type(width) is int:
        return value[:max(0, width)]
    result, used = [], 0
    for char in value:
        cells = 0 if unicodedata.combining(char) else 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1
        if used + cells > max(0, width):
            break
        result.append(char)
        used += cells
    return "".join(result)


def wrap_cells(value, width, initial_indent="", subsequent_indent="", preserve_tokens=False):
    """Wrap whitespace-normalized prose in linear character work.

    A glyph wider than the available row is emitted intact; width is never a
    reason to discard a character. Indents are caller-owned and may themselves
    exceed the requested width. With preserve_tokens, an unbreakable
    identifier/path occupies its own logical line and soft-wraps in the
    terminal; ordinary surrounding prose still wraps at word boundaries.
    """
    width = max(1, width)
    result, line = [], initial_indent
    prefix = initial_indent
    prefix_width = display_cells(prefix)
    continuation_width = display_cells(subsequent_indent)
    used = prefix_width
    for word in str(value).split():
        ascii_word = word.isascii()
        cells = None if ascii_word else [
            0 if unicodedata.combining(char) else
            2 if unicodedata.east_asian_width(char) in ("W", "F") else 1
            for char in word]
        word_width = len(word) if ascii_word else sum(cells)
        separator = " " if used > prefix_width else ""
        if used + len(separator) + word_width <= width:
            line += separator + word
            used += len(separator) + word_width
            continue
        if line != prefix:
            result.append(line)
            prefix, prefix_width = subsequent_indent, continuation_width
            line, used = prefix, prefix_width
        if preserve_tokens and prefix_width + word_width > width:
            result.append(prefix + word)
            prefix, prefix_width = subsequent_indent, continuation_width
            line, used = prefix, prefix_width
            continue
        start = 0
        while prefix_width + word_width > width:
            room = max(1, width - prefix_width)
            if ascii_word:
                taken = min(len(word) - start, int(room))
                end = start + taken
            else:
                end, taken = start, 0
                while end < len(word) and taken + cells[end] <= room:
                    taken += cells[end]
                    end += 1
                if end == start:
                    end, taken = start + 1, cells[start]
            result.append(prefix + word[start:end])
            start, word_width = end, word_width - taken
            prefix, prefix_width = subsequent_indent, continuation_width
            line, used = prefix, prefix_width
            if start == len(word):
                break
        line += word[start:]
        used += word_width
    if line != prefix or not result:
        result.append(line)
    return result


def compact_transfer(done, total, elapsed, width, label="Transfer"):
    def amount(value):
        for unit, divisor in (("TiB", 1024 ** 4), ("GiB", 1024 ** 3), ("MiB", 1024 ** 2), ("KiB", 1024)):
            if value >= divisor:
                return ("%.2f" % (value / divisor)).rstrip("0").rstrip(".") + unit
        return str(value) + "B"
    def duration(seconds):
        seconds = max(0, int(seconds))
        if seconds >= 3600:
            return "%dh%02dm" % (seconds // 3600, seconds // 60 % 60)
        return "%dm%02ds" % (seconds // 60, seconds % 60)
    bounded = max(0, min(done, total))
    fraction = bounded / total if total else 0.0
    valid_time = isinstance(elapsed, (int, float)) and math.isfinite(elapsed) and elapsed > 0
    eta = "?" if not valid_time or done <= 0 else "~" + duration((total - bounded) * elapsed / done)
    percent = "%5.1f%%" % (fraction * 100)
    sizes = amount(done) + "/" + amount(total)
    rate = amount(int(done / elapsed)) + "/s" if valid_time and done > 0 else "rate ?"
    bar_size = 16 if width >= 100 else 10
    filled = int(fraction * bar_size)
    bar = "[" + "#" * filled + "-" * (bar_size - filled) + "]"
    candidates = (
        "%s %s %s %s %s ETA %s | %s elapsed" % (label, bar, percent, sizes, rate, eta, duration(elapsed) if valid_time else "?"),
        "%s %s %s %s %s ETA %s" % (label, bar, percent, sizes, rate, eta),
        "%s %s %s %s ETA %s" % (label, percent, sizes, rate, eta),
        "%s %s ETA %s" % (percent, sizes, eta),
        "%s ETA %s" % (percent, eta),
    )
    return next((item for item in candidates if display_cells(item) <= width), clip_cells(candidates[-1], width))


def readable_bytes(value):
    for unit, divisor in (("TiB", 1024 ** 4), ("GiB", constants.GIB), ("MiB", constants.MIB), ("KiB", 1024)):
        if value >= divisor:
            return "%s %s" % (format(value / divisor, ".2f").rstrip("0").rstrip("."), unit)
    return "%s bytes" % value
