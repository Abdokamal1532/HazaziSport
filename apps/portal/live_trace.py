"""Clean, color-coded terminal diagnostic tracer for /api/live-scores/, /api/enrich/, and Live Pulse."""

from __future__ import annotations

import os
from datetime import datetime

_COLORS = {
    "cyan": "\033[96m",
    "green": "\033[92m",
    "yellow": "\033[93m",
    "magenta": "\033[95m",
    "red": "\033[91m",
    "dim": "\033[90m",
    "bold": "\033[1m",
    "reset": "\033[0m",
}


def trace_box(tag: str, source: str, lines: list[str], color: str = "cyan") -> None:
    """Print a clean structured trace block to the server terminal (skipped in pytest)."""
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return
    c = _COLORS.get(color, "")
    b, d, r = _COLORS["bold"], _COLORS["dim"], _COLORS["reset"]
    ts = datetime.now().strftime("%H:%M:%S")
    bar = "─" * 64
    out = [
        f"\n{c}┌{bar}{r}",
        f"{c}│ {b}[{tag}]{r} {d}{ts}{r}  {c}Source → {b}{source}{r}",
    ]
    for line in lines:
        out.append(f"{c}│{r}  • {line}")
    out.append(f"{c}└{bar}{r}")
    print("\n".join(out), flush=True)
