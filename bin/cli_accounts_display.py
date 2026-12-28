"""Shared table layout, quota labels and relative reset times."""

import json
import math
import os
import re
import select
import shutil
import sys
import termios
import time
import tty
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
    return {
        "label": clean(label),
        "remaining_percent": round(max(0, min(100, value)), 4)
        if value is not None
        else None,
        "reset_seconds": max(0, int(seconds)) if seconds is not None else None,
    }


def percent(value):
    if value is None:
        return "?"
    if 0 < value < 1:
        return "<1%"
    if 99 < value < 100:
        return ">99%"
    return f"{value:.0f}%"


def plain(item):
    if isinstance(item, str):
        return clean(item)
    seconds = item["reset_seconds"]
    text = f"{item['label']} left {percent(item['remaining_percent']):>4}"
    if seconds is None:
        return text
    return text + (
        " (reset due)" if seconds <= 0 else f" (resets in {duration(seconds)})"
    )


def record(name, email, selected, aliases=(), limits=(), error=None, health=None):
    return {
        "name": clean(name),
        "email": clean(email) if "@" in email else None,
        "identity": clean(email),
        "active": selected,
        "aliases": sorted(aliases),
        "limits": [v for v in limits if isinstance(v, dict)],
        "notes": [clean(v) for v in limits if isinstance(v, str)],
        "error": clean(error) if error else None,
        "health": health,
    }


def color(text, role):
    if "NO_COLOR" in os.environ or os.environ.get("TERM") == "dumb":
        return text
    theme = os.getenv("CLI_ACCOUNTS_THEME", "auto")
    light = theme == "light" or (
        theme == "auto" and os.getenv("COLORFGBG", "").split(";")[-1] in ("7", "15")
    )
    palette = {
        "high": (22, 79),
        "mid": (130, 221),
        "low": (160, 210),
        "accent": (25, 111),
        "muted": (240, 246),
        "title": (17, 195),
    }
    code = palette[role][not light]
    return f"\033[38;5;{code}m{text}\033[0m"


def clip(text, width):
    if len(text) <= width:
        return text
    return text[: max(0, width - 1)] + "…"


def gauge(item, bar):
    value = item["remaining_percent"]
    seconds = item["reset_seconds"]
    label = item["label"]
    reset = "" if seconds is None else "  " + duration(seconds).ljust(7)
    role = (
        "muted"
        if value is None
        else "low"
        if value < 20
        else "mid"
        if value <= 50
        else "high"
    )
    meter = ""
    if bar and value is not None:
        full = round(bar * value / 100)
        if 0 < value < 100:
            full = max(1, min(bar - 1, full))
        meter = color("━" * full, role) + color("─" * (bar - full), "muted") + " "
    return (
        f"{label} "
        + meter
        + color(f"{percent(value):>4}", role)
        + color(reset, "muted")
    )


def width(text):
    return len(re.sub(r"\033\[[0-9;]*m", "", text))


def render(entries, mode, columns=None):
    if not entries:
        print("No saved accounts yet.")
        return
    if columns is None and not sys.stdout.isatty():
        lines = []
        for e in entries:
            extra = [plain(v) for v in e["limits"]] + e["notes"]
            if e["error"] or e["health"]:
                extra.append(e["error"] or e["health"])
            lines.append(
                row(e["name"], e["identity"], e["active"], extra, e["aliases"])
            )
        print_rows(lines)
        return
    columns = columns or shutil.get_terminal_size().columns
    names = min(max(len(e["name"]) for e in entries), max(8, columns // 4))

    def details(e, bar):
        parts = [gauge(v, bar) for v in e["limits"]] + e["notes"]
        if e["error"]:
            parts.append(color(e["error"], "low"))
        elif e["health"]:
            parts.append(color(e["health"], "high" if e["health"] == "OK" else "mid"))
        return color("  │  ", "muted").join(parts)

    identities = [
        e["identity"] + (" [" + ", ".join(e["aliases"]) + "]" if e["aliases"] else "")
        for e in entries
    ]
    room = columns - names - 7
    for bar in (10, 6, 0):
        cells = [details(e, bar) for e in entries]
        available = room - max(map(width, cells))
        if available >= max(map(len, identities)):
            break
    emails = min(max(map(len, identities)), max(12, available))
    for e, identity, cell in zip(entries, identities, cells):
        label = clip(e["name"], names).ljust(names)
        prefix = color("● " + label, "accent") if e["active"] else "  " + label
        if width(cell) > columns - names - emails - 7 and e["limits"]:
            short = []
            for item in e["limits"]:
                label = {
                    "Weekly": "Wk",
                    "Daily": "Day",
                    "Monthly": "Mo",
                    "Hourly": "Hr",
                }.get(item["label"], item["label"])
                short.append(
                    gauge({**item, "label": label}, 0)
                    .replace("  ", " ")
                    .replace("  ", " ")
                )
            cell = " | ".join(short)
        if not cell and e["active"]:
            cell = color("active", "accent")
        print(
            (
                prefix + "  " + clip(identity, emails).ljust(emails) + "   " + cell
            ).rstrip()
        )


def output(entries, mode, as_json):
    if as_json:
        print(json.dumps(entries, allow_nan=False))
    else:
        render(entries, mode)
    return int(any(e["error"] for e in entries))


def picker(entries, tool):
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise SystemExit("Run in a terminal to pick a profile, or pass its name.")
    if not entries:
        raise SystemExit(f"No profiles. Run {tool}-use login 1.")
    index = next((i for i, e in enumerate(entries) if e["active"]), 0)
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setcbreak(fd)
        print("\033[?1049h\033[?25l", end="")
        while True:
            cols, lines = shutil.get_terminal_size()
            size = max(1, lines - 5)
            start = max(0, min(index - size // 2, len(entries) - size))
            print(
                "\033[H\033[2J"
                + color(f"  {tool.upper()}    Select an account", "title")
                + "\n"
            )
            for i in range(start, min(len(entries), start + size)):
                e = entries[i]
                label = (
                    "› " if i == index else "  "
                ) + f"{e['name']:<9}  {e['identity']}"
                if e["aliases"]:
                    label += " [" + ", ".join(e["aliases"]) + "]"
                if e["active"]:
                    label += "  ● active"
                label = clip(label, max(1, cols - 2))
                print(color(label, "accent") if i == index else label)
            print(
                color("\n  ↑ ↓  move    enter  select    esc  cancel", "muted"),
                end="",
                flush=True,
            )
            key = os.read(fd, 1)
            if key == b"\x1b":
                if not select.select([fd], [], [], 0.15)[0]:
                    return None
                if os.read(fd, 1) not in (b"[", b"O"):
                    return None
                key = os.read(fd, 1)
            if key in (b"A", b"k"):
                index = (index - 1) % len(entries)
            elif key in (b"B", b"j"):
                index = (index + 1) % len(entries)
            elif key in (b"\r", b"\n"):
                return entries[index]["name"]
            elif key in (b"", b"q", b"\x04"):
                return None
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)
        print("\033[?25h\033[?1049l", end="", flush=True)
