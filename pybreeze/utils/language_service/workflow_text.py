"""Where a position in a workflow's text is, read from the lines' indentation.

A workflow being written is rarely valid YAML, so its text is not parsed. The
lines above the position say which mappings and lists are still open there,
which is enough to know what may be written next. Only the block style is read;
what stands inside a flow collection (``{...}``) or a folded text is taken as it looks.
"""
from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

from pybreeze.utils.language_service.workflow_schema import ITEM

# A key, plain or in quotes, and the colon that makes it one
_KEY = re.compile(r"""(?P<quote>["']?)(?P<name>[^\s"'#:{}\[\],&*!|>%@`-][^"'#:]*)(?P=quote):(?=\s|$)""")
# A list entry's dash, and the spaces up to what it holds
_DASH = re.compile("-(?: +|$)")
# The key a workflow is under, and the one that holds its steps
_JOBS, _STEPS = "jobs", "steps"


@dataclass(frozen=True)
class _Entry:
    """A list's dash or a mapping's key, and the column it is at."""

    column: int
    name: str


@dataclass(frozen=True)
class WorkflowPlace:
    """What a position in a workflow is part of.

    :param path: the keys and list entries that are open there, outermost first. For
        a value, its key is the last
    :param is_value: whether a key's value goes there, rather than a key
    :param present: the keys its mapping holds already
    :param written: what is written of the key or value so far
    """

    path: tuple[str, ...]
    is_value: bool
    present: frozenset[str]
    written: str


def _entries(line: str) -> list[_Entry]:
    """The dashes and the key *line* starts with, from left to right."""
    found = []
    column = len(line) - len(line.lstrip(" "))
    while (dash := _DASH.match(line, column)) is not None:
        found.append(_Entry(column, ITEM))
        column = dash.end()
    key = _KEY.match(line, column)
    if key is not None:
        found.append(_Entry(column, key["name"]))
    return found


def _is_written_on(line: str) -> bool:
    return bool(line.strip()) and not line.lstrip().startswith("#")


def _written_before(before: str) -> str:
    """The key or value being written at the end of *before*."""
    start = len(before)
    while start and (before[start - 1].isalnum() or before[start - 1] in "_-"):
        start -= 1
    return before[start:]


def _open_above(lines: Iterable[str], column: int, in_item: bool) -> tuple[tuple[str, ...], set[str]]:
    """What is open above a key at *column*, and the keys of its mapping that stand above it.

    :param lines: the lines above, the nearest first
    :param column: where the key is, or the dash of its list entry when *in_item*
    :param in_item: whether a list entry is open at *column*
    """
    path: list[str] = []
    beside: set[str] = set()
    for line in lines:
        if not _is_written_on(line):
            continue
        for entry in reversed(_entries(line)):
            is_key = entry.name != ITEM
            # A list may stand at the column of the key that holds it
            if entry.column < column or (entry.column == column and in_item and is_key):
                path.insert(0, entry.name)
                column, in_item = entry.column, not is_key
            elif entry.column == column and is_key and not path:
                beside.add(entry.name)
    return tuple(path), beside


def _keys_below(lines: Iterable[str], column: int) -> set[str]:
    """The keys of the mapping at *column* that stand below the position."""
    found = set()
    for line in lines:
        if not _is_written_on(line):
            continue
        entries = _entries(line)
        if len(line) - len(line.lstrip(" ")) < column:
            break
        found.update(entry.name for entry in entries[:1] if entry.column == column and entry.name != ITEM)
    return found


def place_at(text: str, line: int, index: int) -> WorkflowPlace:
    """What the position before character *index* of line *line* of *text* is part of; both from 0."""
    lines = text.splitlines()
    here = lines[line] if line < len(lines) else ""
    before = here[:index]
    written = _written_before(before)
    entries = _entries(before)
    dashes = [entry for entry in entries if entry.name == ITEM]
    key = next((entry for entry in entries if entry.name != ITEM), None)
    column = key.column if key is not None else len(before) - len(written)
    above, beside = _open_above(reversed(lines[:line]), dashes[0].column if dashes else column, bool(dashes))
    # Behind a dash is the first key of a list entry: the others of its mapping stand below it
    above += (ITEM,) * len(dashes)
    if key is not None:
        return WorkflowPlace((*above, key.name), True, frozenset(), written)
    return WorkflowPlace(above, False, frozenset(beside | _keys_below(lines[line + 1:], column)), written)


def key_at(text: str, line: int, index: int) -> tuple[tuple[str, ...], int, int] | None:
    """The key that character *index* of line *line* is in: its path, and where it starts and ends in the line."""
    lines = text.splitlines()
    here = lines[line] if line < len(lines) else ""
    entry = next((entry for entry in _entries(here) if entry.name != ITEM), None)
    if entry is None:
        return None
    end = _KEY.match(here, entry.column).end("name")
    if not entry.column <= index <= end:
        return None
    return place_at(text, line, here.index(":", end) + 1).path, entry.column, end


def _top_and_under_jobs(text: str) -> tuple[set[str], str | None]:
    """The keys at the top of *text*, and the first thing under ``jobs`` when there is something."""
    top: set[str] = set()
    under_jobs = None
    last = ""
    for line in filter(_is_written_on, text.splitlines()):
        for entry in _entries(line)[:1]:
            # A list may stand at the column of the key that holds it
            if entry.column == 0 and (entry.name != ITEM or not top):
                top.add(entry.name)
            elif last == _JOBS:
                under_jobs = entry.name
            last = entry.name
    return top, under_jobs


def may_be_workflow(text: str, top_keys: frozenset[str]) -> bool:
    """Whether *text* is a TestPioneer workflow, or a file that may still become one.

    Other tools' files are YAML too. A file is another tool's when it holds a
    key at its top that a workflow does not know, or something else than the
    steps under ``jobs`` (GitHub Actions has the names of its jobs there).

    :param top_keys: the keys a workflow may have at its top
    """
    top, under_jobs = _top_and_under_jobs(text)
    return top <= top_keys and under_jobs in (None, _STEPS)


def is_workflow(text: str, top_keys: frozenset[str]) -> bool:
    """Whether *text* is a TestPioneer workflow by now: it has its steps under ``jobs``."""
    return may_be_workflow(text, top_keys) and _top_and_under_jobs(text)[1] == _STEPS
