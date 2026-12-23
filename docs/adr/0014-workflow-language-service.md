# 0014. TestPioneer says itself what a workflow may hold and what is wrong with one

- **Status**: Accepted
- **Date**: 2026-12-23
- **Code**: `pybreeze/utils/language_service/` (`framework_process.py`, `workflow_probe.py`, `workflow_schema.py`,
  `workflow_text.py`, `workflow_adapter.py`, `lsp_server.py`), `pybreeze/pybreeze_ui/syntax/workflow_keywords.py`;
  `test_workflow_language_service.py`, `test_workflow_probe.py`, `test_language_server_launch.py`

## Context

[0010](0010-action-language-server.md) gave the action scripts (JSON) completion and diagnostics. A TestPioneer
workflow is YAML, and all the IDE knew of one was a list of 13 keys kept by hand for the highlighter, which missed
every key added since. TestPioneer 0.1.38 describes itself: `schema` prints the JSON Schema of a workflow, and
`validate` checks one and prints what is wrong as JSON.

## Decision

1. **PyBreeze has no rule of its own about a workflow.** Keys, values and descriptions come from `schema`,
   problems from `validate`, both run in the interpreter that runs the workflows. The editor and a run cannot disagree.
2. **An adapter of its own, in the same server.** `WorkflowLanguageAdapter` implements the contract of
   [0004](0004-language-service-adapter.md). The server gives it the YAML files and gives the frameworks of 0010 the JSON.
3. **Checked as a file is opened and saved.** `validate` takes about half a second. JEditor sends a change just before
   it asks for a completion, which must not wait that long.
4. **The place of the cursor is read from the indentation**, not from parsed YAML: a file being written seldom parses.
5. **Another tool's YAML is left alone.** A file is a workflow when its steps are under `jobs` and every key at its top
   is one TestPioneer knows.
6. **Missing scripts are not reported in the editor** (`--no_file_check`): their paths are relative to the folder the
   workflow is run from. The menu's Validate runs there, and reports them.

## Alternatives considered

- **`yaml-language-server` with the published schema.** It needs Node, does not know TestPioneer's lint rules, and would
  need the schema chosen per file.
- **Importing `test_pioneer.validation` in the server.** Faster, but it is the server's interpreter and not the one that
  runs the workflows, and 0010 keeps every framework out of the server's process.
- **Translating the messages.** TestPioneer owns them, and they change with its releases.

## Consequences

- A key a TestPioneer release adds is completed, described and coloured the day that release is installed.
- `test_pioneer>=0.1.38` is needed. With an older one a workflow is shown without help, and the log says why.
- After an edit, the marks stay as they were until the file is saved.
- Flow collections (`{...}`) and folded texts are not looked into for completion.
