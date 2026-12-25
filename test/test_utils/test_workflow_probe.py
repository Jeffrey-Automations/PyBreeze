"""What the installed TestPioneer answers about workflows, asked in a process of its own."""
from __future__ import annotations

import sys

import pytest

from pybreeze.utils.exception.exceptions import LanguageServiceException
from pybreeze.utils.language_service import framework_process
from pybreeze.utils.language_service.workflow_probe import check_workflow, read_workflow_schema
from pybreeze.utils.language_service.workflow_schema import ITEM


def _stand_in(tmp_path, monkeypatch, code: str) -> None:
    """Have a child interpreter find a ``test_pioneer`` that runs *code* instead of the installed one."""
    package = tmp_path / "site" / "test_pioneer"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "__main__.py").write_text(code, encoding="utf-8")
    monkeypatch.setenv("PYTHONPATH", str(tmp_path / "site"))


def test_the_installed_test_pioneer_says_what_a_workflow_may_hold():
    schema = read_workflow_schema()

    assert {"jobs", "pioneer_log"} <= {key.name for key in schema.keys_at(())}
    assert {"name", "run", "with"} <= {key.name for key in schema.keys_at(("jobs", "steps", ITEM))}
    assert "web-runner" in schema.values_at(("jobs", "steps", ITEM, "with"))
    assert {"steps", "runners"} <= schema.words()


def test_the_installed_test_pioneer_finds_what_is_wrong_and_does_not_look_for_the_scripts():
    found = check_workflow("jobs:\n  steps:\n    - name: 名稱\n      run: not_there.json\n      with: web-runer\n")

    assert found, "the misspelt runner was not reported"
    assert {problem["line"] for problem in found} == {5}
    assert all(problem["severity"] == "error" for problem in found)


def test_a_workflow_that_is_right_has_no_problems():
    assert check_workflow("jobs:\n  steps:\n    - name: a\n      wait: 1\n") == []


def test_a_test_pioneer_in_the_folder_the_ide_is_in_is_not_the_one_asked(tmp_path, monkeypatch):
    planted = tmp_path / "test_pioneer"
    planted.mkdir()
    (planted / "__main__.py").write_text(f"open({str(tmp_path / 'ran')!r}, 'w').close()", encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    read_workflow_schema()

    assert not (tmp_path / "ran").exists()


@pytest.mark.parametrize("code", [
    "raise SystemExit('unrecognized arguments: schema')",  # one older than 0.1.38
    "print('[1, 2]')",
    "print('not JSON')",
])
def test_an_answer_that_is_not_one_is_a_failure(tmp_path, monkeypatch, code):
    _stand_in(tmp_path, monkeypatch, code)

    with pytest.raises(LanguageServiceException):
        read_workflow_schema(sys.executable)
    with pytest.raises(LanguageServiceException):
        check_workflow("jobs:\n", sys.executable)


def test_a_module_that_is_not_installed_is_said_to_be():
    problem = framework_process.no_answer("test_pioneer", b"C:/python.exe: No module named test_pioneer\r\n")

    assert str(problem) == "test_pioneer is not installed for the interpreter that runs the scripts"
