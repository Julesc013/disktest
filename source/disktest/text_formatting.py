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


def wrap_role_spans(spans, width):
    """Wrap code-owned words before styling; each row contains (text, role).

    Spans are complete token groups separated by whitespace. Retain the
    current role across word spaces, never carry SGR across rows.
    """
    words = [(word, role) for text, role in spans for word in str(text).split()]
    plain = " ".join(word for word, _role in words)
    roles = []
    for index, (word, role) in enumerate(words):
        if index:
            roles.append(role if role == words[index - 1][1] else "normal")
        roles.extend([role] * len(word))
    result, offset = [], 0
    for row in wrap_cells(plain, width):
        while offset < len(plain) and plain[offset] == " ":
            offset += 1
        runs = []
        for char, role in zip(row, roles[offset:offset + len(row)]):
            if runs and runs[-1][1] == role:
                runs[-1] = (runs[-1][0] + char, role)
            else:
                runs.append((char, role))
        offset += len(row)
        result.append(runs)
    return result


def progress_bar(fraction, blocks=False, *, cells=20):
    filled = max(0, min(cells, int(fraction * cells)))
    full, empty = ("█", "░") if blocks else ("#", "-")
    return "[" + full * filled + empty * (cells - filled) + "]"


def compact_transfer(done, total, elapsed, width, label="Transfer", blocks=False):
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
    bar = progress_bar(fraction, blocks)
    candidates = (
        "%s %s %s %s %s ETA %s | %s elapsed" % (label, bar, percent, sizes, rate, eta, duration(elapsed) if valid_time else "?"),
        "%s %s %s %s %s ETA %s" % (label, bar, percent, sizes, rate, eta),
        "%s %s %s %s ETA %s" % (label, percent, sizes, rate, eta),
        "%s %s ETA %s" % (percent, sizes, eta),
        "%s ETA %s" % (percent, eta),
    )
    return next((item for item in candidates if display_cells(item) <= width), clip_cells(candidates[-1], width))



def confirmed_transfer(confirmed, total, reported, elapsed, width, label, blocks=False):
    """Render stage proof and provisional bytes separately; finality is elsewhere."""
    if confirmed >= total:
        candidates = (
            "%s: verifying %s; confirmed %s" % (label, readable_bytes(total), readable_bytes(confirmed)),
            "%s: full coverage; verifying" % label,
            "Full coverage; verifying",
        )
    else:
        fraction = confirmed / total
        # Avoid rounding a partial current obligation to 100%.
        percent = min(99.9, fraction * 100.0)
        bar = progress_bar(fraction, blocks)
        quantities = "%s / %s confirmed" % (readable_bytes(confirmed), readable_bytes(total))
        pending = max(0, reported - confirmed)
        extra = "; +%s reported" % readable_bytes(pending) if pending else ""
        rate = ""
        if (type(elapsed) in (float, int) and math.isfinite(elapsed)
                and elapsed > 0 and confirmed > 0):
            # ETA applies only to confirmed progress at the observed rate.
            seconds = int((total - confirmed) * elapsed / confirmed)
            rate = " ETA ~%dm%02ds" % divmod(max(0, seconds), 60)
        candidates = (
            "%s %s %.1f%% %s%s%s" % (label, bar, percent, quantities, extra, rate),
            "%s %s %.1f%% %s%s" % (label, bar, percent, quantities, extra),
            "%s %.1f%% %s%s" % (label, percent, quantities, extra),
            "%.1f%% confirmed%s" % (percent, extra),
            "%.1f%% confirmed" % percent,
        )
    return next((row for row in candidates if display_cells(row) <= width),
                clip_cells(candidates[-1], width))

def exact_parent_range(start, length):
    """Describe a recorded logical interval without rounding or granting authority."""
    if type(start) is not int or type(length) is not int or start < 0 or length <= 0:
        return None
    return "parent bytes %d through %d inclusive (%d bytes)" % (start, start + length - 1, length)


def readable_bytes(value):
    for unit, divisor in (("TiB", 1024 ** 4), ("GiB", constants.GIB), ("MiB", constants.MIB), ("KiB", 1024)):
        if value >= divisor:
            return "%s %s" % (format(value / divisor, ".2f").rstrip("0").rstrip("."), unit)
    return "%s bytes" % value


def surface_progress(values, width, blocks=False):
    """One live row. The bar advances on accepted evidence only."""
    cycle, goal = values["cycle"], values["cycles"]
    confirmed, total = values["done"], values["total"]
    active, limit = values["active"], values["limit"]
    speed = values.get("rate")
    verified = min(1.0, max(0.0, confirmed / total))
    fraction = ((cycle - 1 + verified) / goal) if goal else min(1.0, active / limit)
    percent = "100.0%" if goal and cycle == goal and confirmed == total else "%.1f%%" % min(99.9, 100 * fraction)
    valid = type(speed) in (float, int) and math.isfinite(speed) and speed > 0
    rate = ("%g MiB/s" % round(speed / 1048576, 1)) if valid else "rate ?"
    left = (max(0, (goal - cycle + 1) * total - confirmed) / speed if goal and valid else None)
    if limit:
        remaining = max(0, limit - active)
        left = min(left, remaining) if left is not None else remaining
    def duration(seconds):
        minutes, sec = divmod(int(seconds), 60)
        hours, minute = divmod(minutes, 60)
        return ("%dh%02dm" % (hours, minute)) if hours else ("%dm%02ds" % (minute, sec))
    eta = "ETA " + ("~" + duration(left) if left is not None else "?")
    label = "Cycle %s" % cycle + ("/%s" % goal if goal else " timed")
    bar = progress_bar(fraction, blocks)
    extra = max(0, values["reported"] - confirmed)
    phase = "verified"
    if extra:
        phase = "+%s %s" % (readable_bytes(extra), "peak reported" if values.get("peak") else "reported")
    if not goal:
        phase = "time used"
    for row in (" ".join((values["label"], label, bar, percent, rate, eta, duration(active), phase)),
                " ".join((label, bar, percent, rate, eta, phase)),
                " ".join((label, bar, percent, rate, eta))):
        if display_cells(row) <= width:
            return row

    # Reserve space for rate and ETA before sizing the compact bar.
    essential = " ".join((label, percent, rate, eta))
    spare = width - display_cells(essential)
    cells = spare - 3  # brackets and one space
    if cells > 0:
        bar = progress_bar(fraction, blocks, cells=cells)
        return " ".join((label, bar, percent, rate, eta))
    if spare >= 0:
        return essential

    rows = (" ".join((label, bar, percent)), " ".join((label, percent, eta)), label + " " + percent)
    return next((row for row in rows if display_cells(row) <= width), clip_cells(rows[-1], width))
