"""TestPioneer workflows in the editor: which keys go where, what a key does, and what is wrong.

The schema is the one TestPioneer 0.1.38 prints (``fixtures/language_service``),
the first release that prints one. Nothing here needs Qt or a TestPioneer.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from pybreeze.extend_multi_language.extend_english import pybreeze_english_word_dict as WORDS
from pybreeze.utils.exception.exceptions import LanguageServiceException
from pybreeze.utils.language_service.lsp_server import ActionLanguageServer
from pybreeze.utils.language_service.service_adapter import Position, Severity, TextDocument
from pybreeze.utils.language_service.workflow_adapter import WorkflowLanguageAdapter
from pybreeze.utils.language_service.workflow_schema import ITEM, WorkflowSchema
from pybreeze.utils.language_service.workflow_text import is_workflow, may_be_workflow, place_at

SCHEMA = WorkflowSchema(json.loads(
    (Path(__file__).parent / "fixtures" / "language_service" / "test_pioneer.schema.json").read_text(encoding="utf-8")))
TOP_KEYS = frozenset(key.name for key in SCHEMA.keys_at(()))
STEP = ("jobs", "steps", ITEM)
URI = "file:///project/run.yml"
WORKFLOW = """\
jobs:
  steps:
    - name: first
      run: a.json
      with: web-runner
"""
# TestPioneer counts lines and columns from 1
PROBLEM = {"severity": "error", "code": "schema", "message": "not one of the runners", "line": 5, "column": 13}


def _place(text: str):
    """The place of the ``|`` in *text*, and the text without it."""
    before, after = text.split("|")
    lines = before.split("\n")
    return place_at(before + after, len(lines) - 1, len(lines[-1]))


def _completed(text: str, found: list[dict] | None = None) -> list[str]:
    before, after = text.split("|")
    lines = before.split("\n")
    adapter = WorkflowLanguageAdapter(SCHEMA, lambda _text: found or [])
    return [item.label for item in adapter.complete(
        TextDocument(URI, before + after), Position(len(lines) - 1, len(lines[-1])))]


# ----------------------------------------------------------------------
# Where a position is
# ----------------------------------------------------------------------

@pytest.mark.parametrize(("text", "path"), [
    ("|", ()),
    ("jobs:\n  |", ("jobs",)),
    ("jobs:\n  steps:\n    - |", STEP),
    ("jobs:\n  steps:\n    - na|", STEP),
    ("jobs:\n  steps:\n    - name: a\n      |", STEP),
    ("jobs:\n  steps:\n    - name: a\n\n      # note\n      wi|", STEP),
    ("jobs:\n  steps:\n    - name: a\n      parallel_run:\n        |", (*STEP, "parallel_run")),
    ("jobs:\n  steps:\n    - name: a\n      parallel_run:\n        runners:\n          - |",
     (*STEP, "parallel_run", "runners", ITEM)),
    # The list at the column of the key that holds it
    ("jobs:\n  steps:\n  - name: a\n    |", STEP),
    ("report_formats:\n- |", ("report_formats", ITEM)),
    # After a deeper step, back in the next one
    ("jobs:\n  steps:\n    - name: a\n      parallel_run:\n        runners: []\n    - |", STEP),
    ("jobs:\n  steps: []\n|", ()),
])
def test_a_position_is_in_the_mappings_and_lists_open_above_it(text, path):
    place = _place(text)

    assert place.path == path
    assert not place.is_value


@pytest.mark.parametrize("text", [
    "jobs:\n  steps:\n    - name: a\n      with: |",
    "jobs:\n  steps:\n    - with: web|",
    'jobs:\n  steps:\n    - "with": |',
])
def test_a_position_behind_a_key_is_its_value(text):
    place = _place(text)

    assert place.path == (*STEP, "with")
    assert place.is_value


def test_the_keys_of_the_same_mapping_are_known_above_and_below_but_not_the_next_steps():
    place = _place("jobs:\n  steps:\n    - name: a\n      |\n      with: x\n    - name: b\n      run: c\n")

    assert place.present == {"name", "with"}


def test_a_path_or_an_address_is_not_a_key():
    assert _place("jobs:\n  steps:\n    - name: a\n      run: C:/x.json|").path == (*STEP, "run")


# ----------------------------------------------------------------------
# Whose file it is
# ----------------------------------------------------------------------

@pytest.mark.parametrize("text", [
    WORKFLOW, "pioneer_log: a.log\n" + WORKFLOW, "jobs:\n  steps:\n",
    "report_formats:\n- json\n" + WORKFLOW,
    # Not valid YAML, still a workflow
    WORKFLOW + "    - name: [\n",
])
def test_a_file_with_its_steps_under_jobs_is_a_workflow(text):
    assert is_workflow(text, TOP_KEYS)


@pytest.mark.parametrize("text", [
    "name: CI\non: push\njobs:\n  test:\n    steps:\n      - run: x\n",  # GitHub Actions
    "jobs:\n  test:\n    steps:\n      - run: x\n",
    "jobs:\n- job: a\n",  # Azure Pipelines
    "services:\n  web:\n    image: x\n",
    "- a\n- b\n",
])
def test_another_tools_file_is_never_taken_for_one(text):
    assert not may_be_workflow(text, TOP_KEYS)
    assert _completed(text + "|") == []


def test_a_new_file_may_become_a_workflow_and_is_not_checked_as_one():
    assert may_be_workflow("", TOP_KEYS) and may_be_workflow("jobs:\n", TOP_KEYS)
    assert not is_workflow("", TOP_KEYS) and not is_workflow("jobs:\n", TOP_KEYS)


# ----------------------------------------------------------------------
# Completion and hover
# ----------------------------------------------------------------------

def test_the_keys_of_a_step_are_offered_but_not_those_it_has():
    offered = _completed("jobs:\n  steps:\n    - name: a\n      |")

    assert "run" in offered and "with" in offered
    assert "name" not in offered and "jobs" not in offered


def test_the_top_of_a_new_file_and_a_block_have_their_own_keys():
    assert set(_completed("|")) == TOP_KEYS
    assert set(_completed("jobs:\n  steps:\n    - parallel_run:\n        |")) >= {"runners", "scripts"}


@pytest.mark.parametrize("text", [
    "jobs:\n  steps:\n    - with: |",
    "jobs:\n  steps:\n    - parallel_run:\n        runners:\n          - |",
])
def test_where_a_runner_goes_the_runners_are_offered(text):
    assert "web-runner" in _completed(text)
    assert "name" not in _completed(text)


def test_a_value_that_can_be_anything_is_offered_nothing():
    assert _completed("jobs:\n  steps:\n    - run: |") == []


def test_hovering_a_key_says_what_it_does_and_which_values_it_takes():
    adapter = WorkflowLanguageAdapter(SCHEMA, lambda _text: [])

    hover = adapter.hover(TextDocument(URI, WORKFLOW), Position(4, 7))

    assert hover.contents.startswith("with: string\n")
    assert "web-runner" in hover.contents.splitlines()[-1]
    assert (hover.range.start, hover.range.end) == (Position(4, 6), Position(4, 10))


@pytest.mark.parametrize("position", [Position(4, 14), Position(4, 2), Position(40, 0)])
def test_hovering_anything_else_says_nothing(position):
    adapter = WorkflowLanguageAdapter(SCHEMA, lambda _text: [])

    assert adapter.hover(TextDocument(URI, WORKFLOW), position) is None


# ----------------------------------------------------------------------
# Diagnostics
# ----------------------------------------------------------------------

def test_a_problem_marks_the_word_it_is_at_in_test_pioneers_words():
    adapter = WorkflowLanguageAdapter(SCHEMA, lambda _text: [PROBLEM])

    (found,) = adapter.diagnose(TextDocument(URI, WORKFLOW))

    assert (found.range.start, found.range.end) == (Position(4, 12), Position(4, 22))
    assert (found.message, found.code, found.source) == ("not one of the runners", "schema", "test_pioneer")
    assert found.severity is Severity.ERROR


def test_a_problem_after_an_emoji_is_placed_in_utf_16_units():
    text = WORKFLOW.replace("name: first", "name: \U0001F600 first")
    adapter = WorkflowLanguageAdapter(SCHEMA, lambda _text: [{**PROBLEM, "line": 3, "column": 15}])

    (found,) = adapter.diagnose(TextDocument(URI, text))

    assert found.range.start == Position(2, 15)


def test_a_problem_without_a_place_is_shown_at_the_top():
    adapter = WorkflowLanguageAdapter(SCHEMA, lambda _text: [{"severity": "warning", "line": None, "column": None}])

    (found,) = adapter.diagnose(TextDocument(URI, WORKFLOW))

    assert found.range.start == Position(0, 0)
    assert found.severity is Severity.WARNING


def test_what_is_not_a_schema_is_refused():
    with pytest.raises(LanguageServiceException):
        WorkflowSchema(["not", "a", "schema"])


def test_a_schema_that_refers_to_itself_is_read_to_an_end():
    schema = WorkflowSchema({"properties": {"a": {"$ref": "#/$defs/loop"}}, "$defs": {"loop": {"$ref": "#/$defs/loop"}}})

    assert schema.keys_at(("a",)) == ()
    assert schema.words() == {"a"}


# ----------------------------------------------------------------------
# In the language server
# ----------------------------------------------------------------------

def _opened(text: str, uri: str = URI) -> dict:
    return {"jsonrpc": "2.0", "method": "textDocument/didOpen", "params": {
        "textDocument": {"uri": uri, "languageId": "yaml", "version": 1, "text": text}}}


def _changed(text: str) -> dict:
    return {"jsonrpc": "2.0", "method": "textDocument/didChange", "params": {
        "textDocument": {"uri": URI, "version": 2}, "contentChanges": [{"text": text}]}}


def _codes(messages: list[dict]) -> list[list[str]]:
    return [[found["code"] for found in message["params"]["diagnostics"]] for message in messages]


@pytest.fixture
def checked() -> list[str]:
    """The texts that were given to TestPioneer."""
    return []


@pytest.fixture
def adapter(checked) -> WorkflowLanguageAdapter:
    return WorkflowLanguageAdapter(SCHEMA, lambda text: checked.append(text) or [PROBLEM])


def test_a_workflow_is_checked_as_it_is_opened_and_saved_and_not_as_it_changes(adapter, checked):
    server = ActionLanguageServer(WORDS)
    server.offer_workflows(adapter)

    assert _codes(server.handle(_opened(WORKFLOW))) == [["schema"]]
    assert server.handle(_changed(WORKFLOW + "# more\n")) == []
    assert checked == [WORKFLOW]

    saved = server.handle({"jsonrpc": "2.0", "method": "textDocument/didSave", "params": {
        "textDocument": {"uri": URI}, "text": WORKFLOW + "# more\n"}})
    assert _codes(saved) == [["schema"]]
    assert checked == [WORKFLOW, WORKFLOW + "# more\n"]


def test_a_change_is_what_the_next_completion_is_about(adapter):
    server = ActionLanguageServer(WORDS)
    server.offer_workflows(adapter)
    server.handle(_opened(""))
    server.handle(_changed("jobs:\n  steps:\n    - "))

    (answer,) = server.handle({"jsonrpc": "2.0", "id": 1, "method": "textDocument/completion", "params": {
        "textDocument": {"uri": URI}, "position": {"line": 2, "character": 6}}})

    assert "run" in [item["label"] for item in answer["result"]["items"]]


def test_a_workflow_opened_before_test_pioneer_answered_is_checked_when_it_has(adapter):
    server = ActionLanguageServer(WORDS)

    # Nothing is known of it yet, and it is not called bad JSON meanwhile
    assert _codes(server.handle(_opened(WORKFLOW))) == [[]]
    server.handle(_opened("[]", "file:///project/script.json"))
    published = server.offer_workflows(adapter)

    assert [message["params"]["uri"] for message in published] == [URI]
    assert _codes(published) == [["schema"]]


def test_another_yaml_file_is_left_alone(adapter, checked):
    server = ActionLanguageServer(WORDS)
    server.offer_workflows(adapter)

    assert _codes(server.handle(_opened("services:\n  web:\n    image: x\n"))) == [[]]
    assert checked == []


def test_a_test_pioneer_that_fails_costs_the_diagnostics_only():
    def fails(_text):
        raise LanguageServiceException("no answer")

    server = ActionLanguageServer(WORDS)
    server.offer_workflows(WorkflowLanguageAdapter(SCHEMA, fails))

    assert _codes(server.handle(_opened(WORKFLOW))) == [[]]
