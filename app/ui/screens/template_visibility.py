"""Per-INSTALL hiding of print templates (user request, 2026-11-16).

The source keeps every template. A particular installer can ship a plain-text
file, ``hidden_templates.txt``, next to ``PHASEINV2.exe``; every template whose
picker label is listed there is left out of every template picker (فاتورة
مرحلة أولى / مرحلة ثانية / عرض سعر, السندات, كشف الحساب, الفاتورة المبسطة).
No file → nothing is hidden (the normal full build, and every dev/test run).

The file is UTF-8, one picker label per line; blank lines and lines starting
with ``#`` are ignored. A directive line ``@first N`` (user request, 2026-12-01)
additionally limits EVERY picker to its first N templates in that picker's own
order (labels and ``@first`` combine). A label hides that template in whichever picker shows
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
FIRST_DIRECTIVE = "@first"


def _candidate_files() -> list[Path]:
    files: list[Path] = []
    env = os.environ.get(HIDDEN_TEMPLATES_ENV, "").strip()
    if env:
        files.append(Path(env))
    if getattr(sys, "frozen", False):
        files.append(Path(sys.executable).resolve().parent / HIDDEN_TEMPLATES_FILE)
    return files


def _lines(text: str) -> list[str]:
    lines = []
    for raw in text.splitlines():
        line = raw.strip().lstrip("﻿").strip()
        if line and not line.startswith("#"):
            lines.append(line)
    return lines


def parse_hidden_templates(text: str) -> frozenset[str]:
    """The hidden picker labels (``@`` directive lines are not labels)."""
    return frozenset(line for line in _lines(text) if not line.startswith("@"))


def parse_first_limit(text: str) -> "int | None":
    """N from an ``@first N`` line (the last one wins); ``None`` when absent.

    A malformed or non-positive N raises ``ValueError`` so a broken profile
    fails the build/tests instead of silently showing every template.
    """
    limit = None
    for line in _lines(text):
        parts = line.split()
        if parts[0].lower() == FIRST_DIRECTIVE:
            if len(parts) != 2 or not parts[1].isdigit() or int(parts[1]) < 1:
                raise ValueError(f"bad directive in {HIDDEN_TEMPLATES_FILE}: {line!r}")
            limit = int(parts[1])
    return limit


@lru_cache(maxsize=1)
def _install_profile() -> "tuple[frozenset[str], int | None]":
    for path in _candidate_files():
        try:
            text = path.read_text(encoding="utf-8-sig")
        except OSError:
            continue
        try:
            first = parse_first_limit(text)
        except ValueError:
            first = None  # never crash the app over a bad line; labels still apply
        return parse_hidden_templates(text), first
    return frozenset(), None


def hidden_template_labels() -> frozenset[str]:
    """The labels hidden by this install (empty when there is no file)."""
    return _install_profile()[0]


def first_template_limit() -> "int | None":
    """N when this install shows only each picker's first N templates."""
    return _install_profile()[1]


# Tests call ``hidden_template_labels.cache_clear()`` to re-read the profile.
hidden_template_labels.cache_clear = _install_profile.cache_clear  # type: ignore[attr-defined]
first_template_limit.cache_clear = _install_profile.cache_clear  # type: ignore[attr-defined]


def visible_positions(options: Sequence[str]) -> list[int]:
    """1-based positions of the options this install shows, in order."""
    hidden = hidden_template_labels()
    first = first_template_limit()
    return [
        i for i, label in enumerate(options, start=1)
        if label not in hidden and (first is None or i <= first)
    ]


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
    "FIRST_DIRECTIVE",
    "HIDDEN_TEMPLATES_ENV",
    "HIDDEN_TEMPLATES_FILE",
    "choose_visible_template",
    "first_template_limit",
    "hidden_template_labels",
    "parse_first_limit",
    "parse_hidden_templates",
    "visible_positions",
]
