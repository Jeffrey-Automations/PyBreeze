"""The language service of TestPioneer workflows (YAML).

Completion and hover come from the schema TestPioneer publishes, diagnostics
from its own ``validate``: PyBreeze has no rule of its own about a workflow, so
the editor and the run never disagree. The messages are TestPioneer's, in its words.
"""
from __future__ import annotations

import re
from collections.abc import Callable

from pybreeze.utils.language_service.service_adapter import (
    Capability, CompletionItem, Diagnostic, Hover, LanguageServiceAdapter, Position, Range, Severity, TextDocument,
    index_at, utf16_offset,
)
from pybreeze.utils.language_service.workflow_schema import TEST_PIONEER, WorkflowKey, WorkflowSchema
from pybreeze.utils.language_service.workflow_text import is_workflow, key_at, may_be_workflow, place_at

# What is marked for a problem: the key or value it starts at
_MARKED = re.compile(r"[^\s:,\[\]{}]+")


def _line(document: TextDocument, number: int) -> str:
    lines = document.text.splitlines()
    return lines[number] if 0 <= number < len(lines) else ""


def _range(line: str, number: int, start: int, end: int) -> Range:
    return Range(Position(number, utf16_offset(line, start)), Position(number, utf16_offset(line, end)))


def _counted(value: object) -> int:
    """A line or a column TestPioneer counts from 1, counted from 0; 0 when it gives none."""
    return max(value - 1, 0) if isinstance(value, int) else 0


def _described(key: WorkflowKey) -> str:
    return "\n".join(filter(None, (
        f"{key.name}: {key.kind}" if key.kind else key.name, key.doc, " | ".join(key.values))))


class WorkflowLanguageAdapter(LanguageServiceAdapter):
    """Answers about a workflow from what the installed TestPioneer says.

    :param schema: the keys a workflow may hold
    :param check: gives the problems of a workflow's text, as ``validate`` writes them
    """

    def __init__(self, schema: WorkflowSchema, check: Callable[[str], list[dict]]) -> None:
        self._schema = schema
        self._check = check
        self._top_keys = frozenset(key.name for key in schema.keys_at(()))

    @property
    def framework(self) -> str:
        """TestPioneer's import name."""
        return TEST_PIONEER

    def capabilities(self) -> frozenset[Capability]:
        """Everything but go-to-definition: a key is defined in no file."""
        return frozenset({Capability.COMPLETION, Capability.DIAGNOSTICS, Capability.HOVER})

    def complete(self, document: TextDocument, position: Position) -> list[CompletionItem]:
        """The keys that may still be written at *position*, or the values its key takes."""
        if not may_be_workflow(document.text, self._top_keys):
            return []
        index = index_at(_line(document, position.line), position.character)
        place = place_at(document.text, position.line, index)
        values = self._schema.values_at(place.path)
        if place.is_value or values:
            return [CompletionItem(value) for value in values]
        return [CompletionItem(key.name, key.kind, key.doc)
                for key in self._schema.keys_at(place.path) if key.name not in place.present]

    def hover(self, document: TextDocument, position: Position) -> Hover | None:
        """What the key at *position* does."""
        if not may_be_workflow(document.text, self._top_keys):
            return None
        line = _line(document, position.line)
        found = key_at(document.text, position.line, index_at(line, position.character))
        if found is None:
            return None
        path, start, end = found
        key = next((key for key in self._schema.keys_at(path[:-1]) if key.name == path[-1]), None)
        return Hover(_described(key), _range(line, position.line, start, end)) if key is not None else None

    def diagnose(self, document: TextDocument) -> list[Diagnostic]:
        """What TestPioneer finds wrong; nothing for a file that is not a workflow."""
        if not is_workflow(document.text, self._top_keys):
            return []
        return [self._diagnostic(document, problem) for problem in self._check(document.text)]

    @staticmethod
    def _diagnostic(document: TextDocument, problem: dict) -> Diagnostic:
        number, start = _counted(problem.get("line")), _counted(problem.get("column"))
        line = _line(document, number)
        marked = _MARKED.match(line, start)
        return Diagnostic(
            _range(line, number, start, marked.end() if marked is not None else len(line)),
            str(problem.get("message", "")),
            Severity.ERROR if problem.get("severity") == "error" else Severity.WARNING,
            str(problem.get("code", "")), TEST_PIONEER)
