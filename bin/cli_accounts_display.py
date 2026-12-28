"""Shared table layout, quota labels and relative reset times."""

import math
import re
import time
from datetime import datetime


def clean(value):
    text = re.sub(r"\x1b\[[0-9;]*m", "", str(value))
    return " ".join("".join(c if c.isprintable() else " " for c in text).split())


def order(name):
    return (0, int(name)) if name.isascii() and name.isdigit() else (1, name)


def print_rows(rows):
    """Pad each column to the widest entry, without printing absent limits."""
    widths = {}
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths.get(i, 0), len(cell))
    for entry in rows:
        cells = [cell.ljust(widths[i]) for i, cell in enumerate(entry)]
        line = "  ".join(cells[:2])
        if len(cells) > 2:
            line += "  " + " | ".join(cells[2:])
        print(line.rstrip())


def row(name, email, active, limits=(), aliases=()):
    suffix = " (active)" if active else ""
    if aliases:
        suffix += " [" + ", ".join(aliases) + "]"
    return [f"{'*' if active else ' '} {clean(name)}", clean(email + suffix), *limits]


def number(value):
    if isinstance(value, bool):
        return None
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (ValueError, TypeError, OverflowError):
        return None


def duration(seconds):
    if seconds <= 0:
        return "now"
    if seconds < 60:
        return "<1m"
    minutes = int(seconds) // 60
    hours, minutes = divmod(minutes, 60)
    days, hours = divmod(hours, 24)
    if days:
        return f"{days}d {hours}h"
    if hours:
        return f"{hours}h {minutes}m"
    return f"{minutes}m"


def seconds_until(value):
    stamp = number(value)
    if stamp is not None:
        return stamp - time.time()
    if isinstance(value, str):
        try:
            # Python 3.9 and 3.10 need the numeric UTC offset.
            if value.endswith("Z"):
                value = value[:-1] + "+00:00"
            reset = datetime.fromisoformat(value)
            if reset.tzinfo:
                return reset.timestamp() - time.time()
        except (ValueError, OverflowError, OSError):
            pass
    return None


def period(label=None, seconds=None):
    # Never treat the time until reset as the full size of a quota window.
    seconds = number(seconds)
    if seconds and seconds > 0:
        known = {3600: "Hourly", 86400: "Daily", 604800: "Weekly", 2592000: "Monthly"}
        if seconds in known:
            return known[seconds]
        for unit, divisor in (("d", 86400), ("h", 3600), ("m", 60), ("s", 1)):
            if seconds % divisor == 0:
                return f"{int(seconds // divisor)}{unit}"
    text = clean(label or "").replace("_", " ")
    text = re.sub(
        r"\s+(?:limit |quota )?(?:remaining|left)$", "", text, flags=re.IGNORECASE
    )
    text = re.sub(r"\s+(?:limit|quota)$", "", text, flags=re.IGNORECASE)
    key = text.lower().replace("-", " ")
    known = {
        "daily": "Daily",
        "day": "Daily",
        "weekly": "Weekly",
        "week": "Weekly",
        "monthly": "Monthly",
        "month": "Monthly",
        "hourly": "Hourly",
        "five hour": "5h",
        "five hours": "5h",
        "five hourly": "5h",
    }
    match = re.fullmatch(r"(\d+)\s*(?:h|hours?)", key)
    return f"{match[1]}h" if match else known.get(key, text or "Quota")


def limit(label, left, seconds):
    value = number(left)
    if value is None:
        text = f"{label} left    ?"
    else:
        percent = f"{max(0, min(100, value)):.0f}"
        if 0 < value < 1:
            percent = "<1"
        elif 99 < value < 100:
            percent = ">99"
        text = f"{label} left {percent:>3}%"
    if seconds is None:
        return text
    if seconds <= 0:
        return text + " (reset due)"
    return f"{text} (resets in {duration(seconds)})"
