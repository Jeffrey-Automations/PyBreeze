"""A TestPioneer workflow's keys, read from the JSON Schema TestPioneer publishes.

TestPioneer says what a workflow may hold: ``python -m test_pioneer schema``
prints it. Nothing about a key is written down in PyBreeze, so the keys
completed, described and coloured are those of the version installed.

A place in a workflow is a path of keys, with :data:`ITEM` for an entry of a
list: ``("jobs", "steps", ITEM, "with")``.
"""
from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass

from pybreeze.utils.exception.exception_tags import language_metadata_shape_error
from pybreeze.utils.exception.exceptions import LanguageServiceException

# TestPioneer's import name
TEST_PIONEER = "test_pioneer"
# A TestPioneer workflow is YAML, under either of YAML's extensions
WORKFLOW_SUFFIXES = (".yml", ".yaml")
# An entry of a list, in the path of a place in a workflow
ITEM = "[]"

_REFERENCE = "#/$defs/"
# How many references are followed from one to the next: a schema that refers to itself ends there
_MOST_REFERENCES = 10


@dataclass(frozen=True)
class WorkflowKey:
    """One key a workflow may hold at some place.

    :param name: the key
    :param doc: what TestPioneer says it does
    :param kind: the type of its value, as the schema names it; empty when the schema does not say
    :param values: the values it takes, when they are a fixed few
    """

    name: str
    doc: str = ""
    kind: str = ""
    values: tuple[str, ...] = ()


def _mapping(value: object) -> Mapping[str, object]:
    return value if isinstance(value, Mapping) else {}


def _text(value: object) -> str:
    return value if isinstance(value, str) else ""


class WorkflowSchema:
    """The keys and values of a workflow, by place.

    :param schema: the JSON Schema, as TestPioneer prints it
    :raises LanguageServiceException: when it is not the schema of a workflow
    """

    def __init__(self, schema: object) -> None:
        self._schema = _mapping(schema)
        if not _mapping(self._schema.get("properties")):
            raise LanguageServiceException(language_metadata_shape_error.format(framework=TEST_PIONEER))
        self.version = _text(self._schema.get("version"))

    def _resolved(self, node: object) -> Mapping[str, object]:
        """*node*, or what it refers to under ``$defs``."""
        found = _mapping(node)
        for _reference in range(_MOST_REFERENCES):
            name = _text(found.get("$ref"))
            if not name.startswith(_REFERENCE):
                return found
            found = _mapping(_mapping(self._schema.get("$defs")).get(name[len(_REFERENCE):]))
        return {}

    def _at(self, path: tuple[str, ...]) -> Mapping[str, object]:
        """The schema of the place *path*; empty for a place the schema does not know."""
        node = self._resolved(self._schema)
        for part in path:
            node = self._resolved(
                node.get("items") if part == ITEM else _mapping(node.get("properties")).get(part))
        return node

    def _values(self, node: Mapping[str, object]) -> tuple[str, ...]:
        values = node.get("enum")
        return tuple(value for value in values if isinstance(value, str)) if isinstance(values, list) else ()

    def _key(self, name: str, node: object) -> WorkflowKey:
        found = self._resolved(node)
        # A description beside a reference is about this use of what it refers to
        doc = _text(_mapping(node).get("description")) or _text(found.get("description"))
        return WorkflowKey(name, doc, _text(found.get("type")), self._values(found))

    def keys_at(self, path: tuple[str, ...]) -> tuple[WorkflowKey, ...]:
        """The keys the mapping at *path* may hold; none where there is no mapping."""
        return tuple(self._key(name, node) for name, node in _mapping(self._at(path).get("properties")).items())

    def values_at(self, path: tuple[str, ...]) -> tuple[str, ...]:
        """The values that may stand at *path*, when they are a fixed few."""
        return self._values(self._at(path))

    def _nodes(self) -> Iterator[Mapping[str, object]]:
        """Every part of the schema."""
        waiting: list[object] = [self._schema]
        while waiting:
            node = waiting.pop()
            if isinstance(node, Mapping):
                yield node
                waiting.extend(node.values())
            elif isinstance(node, list):
                waiting.extend(node)

    def words(self) -> frozenset[str]:
        """Every key a workflow may hold anywhere: what a highlighter colours."""
        return frozenset(name for node in self._nodes() for name in _mapping(node.get("properties")))
