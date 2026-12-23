"""Ask the installed TestPioneer what a workflow may hold, and what is wrong with one.

Both questions are its own commands (``schema`` and ``validate``, from version
0.1.38), run in the interpreter that runs the workflows
(``framework_process.py``). Neither executes a step.
"""
from __future__ import annotations

import json
import subprocess  # nosec B404 — only the type of a finished process

from pybreeze.utils.exception.exception_tags import language_metadata_shape_error
from pybreeze.utils.exception.exceptions import LanguageServiceException
from pybreeze.utils.language_service.framework_process import ask_in_child, no_answer, script_interpreter
from pybreeze.utils.language_service.workflow_schema import TEST_PIONEER, WorkflowSchema

# How long TestPioneer may take for one answer; it takes about half a second
ANSWER_TIMEOUT_SECONDS = 30.0


def _ask(arguments: list[str], interpreter: str | None, sent: str = "") -> object:
    """What ``python -m test_pioneer`` prints for *arguments*, read as JSON."""
    command = [script_interpreter(TEST_PIONEER, interpreter), "-m", TEST_PIONEER, *arguments]
    done: subprocess.CompletedProcess[bytes] = ask_in_child(TEST_PIONEER, command, ANSWER_TIMEOUT_SECONDS, sent)
    try:
        return json.loads(done.stdout.decode("utf-8", errors="replace"))
    except ValueError:
        raise no_answer(TEST_PIONEER, done.stderr) from None


def read_workflow_schema(interpreter: str | None = None) -> WorkflowSchema:
    """The keys of a workflow, as the TestPioneer of *interpreter* knows them.

    :raises LanguageServiceException: when TestPioneer is not installed there, is
        older than 0.1.38, takes too long, or prints something else than a schema
    """
    return WorkflowSchema(_ask(["schema"], interpreter))


def check_workflow(text: str, interpreter: str | None = None) -> list[dict]:
    """What TestPioneer finds wrong with the workflow *text*.

    The scripts a workflow names are not looked for: they are relative to the
    folder it will be run from, which an open file does not tell.

    :return: the problems as TestPioneer writes them (``validate --format json``)
    :raises LanguageServiceException: when TestPioneer gives no answer
    """
    answer = _ask(["validate", "-", "--format", "json", "--no_file_check"], interpreter, text)
    files = answer.get("files") if isinstance(answer, dict) else None
    if not isinstance(files, list):
        raise LanguageServiceException(language_metadata_shape_error.format(framework=TEST_PIONEER))
    return [problem for file in files if isinstance(file, dict)
            for problem in file.get("diagnostics") or () if isinstance(problem, dict)]
