"""Per-INSTALL hiding of print templates (user request, 2026-11-16).

The source keeps every template. A particular installer can ship a plain-text
file, ``hidden_templates.txt``, next to ``PHASEINV2.exe``; every template whose
picker label is listed there is left out of every template picker (فاتورة
مرحلة أولى / مرحلة ثانية / عرض سعر, السندات, كشف الحساب, الفاتورة المبسطة).
No file → nothing is hidden (the normal full build, and every dev/test run).

The file is UTF-8, one picker label per line; blank lines and lines starting
with ``#`` are ignored. A label hides that template in whichever picker shows
it. For testing, the ``PHASEINV2_HIDDEN_TEMPLATES`` environment variable may
point at such a file.

Pickers keep returning the template's ORIGINAL 1-based position, so every
caller's position → builder mapping stays exactly as it is.
"""

from __future__ import annotations

import os
import sys
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Sequence

HIDDEN_TEMPLATES_FILE = "hidden_templates.txt"
HIDDEN_TEMPLATES_ENV = "PHASEINV2_HIDDEN_TEMPLATES"


def _candidate_files() -> list[Path]:
    files: list[Path] = []
    env = os.environ.get(HIDDEN_TEMPLATES_ENV, "").strip()
    if env:
        files.append(Path(env))
    if getattr(sys, "frozen", False):
        files.append(Path(sys.executable).resolve().parent / HIDDEN_TEMPLATES_FILE)
    return files


def parse_hidden_templates(text: str) -> frozenset[str]:
    labels = set()
    for raw in text.splitlines():
        line = raw.strip().lstrip("﻿").strip()
        if line and not line.startswith("#"):
            labels.add(line)
    return frozenset(labels)


@lru_cache(maxsize=1)
def hidden_template_labels() -> frozenset[str]:
    """The labels hidden by this install (empty when there is no file)."""
    for path in _candidate_files():
        try:
            return parse_hidden_templates(path.read_text(encoding="utf-8-sig"))
        except OSError:
            continue
    return frozenset()


def visible_positions(options: Sequence[str]) -> list[int]:
    """1-based positions of the options this install shows, in order."""
    hidden = hidden_template_labels()
    return [i for i, label in enumerate(options, start=1) if label not in hidden]


def choose_visible_template(
    chooser: Callable[..., "int | None"],
    parent: Any,
    action_label: str,
    options: Sequence[str],
    orientation: str = "horizontal",
) -> "int | None":
    """Run ``chooser`` (``choose_invoice_template``) on the visible options only.

    Returns the picked template's ORIGINAL 1-based position in ``options`` (or
    ``None`` when cancelled), so callers map positions to builders unchanged.
    ``chooser`` is passed in by the caller so tests that patch the caller's own
    ``choose_invoice_template`` keep working.
    """
    positions = visible_positions(options)
    if len(positions) == len(options):
        return chooser(parent, action_label, options, orientation=orientation)
    shown = tuple(options[i - 1] for i in positions)
    choice = chooser(parent, action_label, shown, orientation=orientation)
    if choice is None or not 1 <= choice <= len(positions):
        return None
    return positions[choice - 1]


__all__ = [
    "HIDDEN_TEMPLATES_ENV",
    "HIDDEN_TEMPLATES_FILE",
    "choose_visible_template",
    "hidden_template_labels",
    "parse_hidden_templates",
    "visible_positions",
]
