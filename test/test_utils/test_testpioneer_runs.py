"""A TestPioneer workflow run with its report, and one that is only checked: real child processes."""
from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QDeadlineTimer
from PySide6.QtWidgets import QApplication, QMainWindow, QTabWidget

from pybreeze.extend.process_executor.test_pioneer import test_pioneer_process_manager as manager
from pybreeze.extend_multi_language.update_language_dict import update_language_dict
from pybreeze.pybreeze_ui.report_gui.open_report import open_report
from pybreeze.pybreeze_ui.report_gui.report_viewer_gui import ReportViewerGUI
from pybreeze.utils.execution_report.report_schema import Status

_PASSES = "jobs:\n  steps:\n    - name: a short wait\n      wait: 1\n"
_IS_NOT_VALID = "jobs:\n  steps:\n    - name: broken\n      wait: soon\n"


@pytest.fixture
def window(tmp_path, monkeypatch):
    """What the runs need of the main window, with the working folder at *tmp_path*."""
    QApplication.instance() or QApplication([])
    update_language_dict()
    monkeypatch.chdir(tmp_path)
    main_window = QMainWindow()
    main_window.tab_widget = QTabWidget(main_window)
    main_window.current_run_code_window = []
    main_window.python_compiler = None
    main_window.encoding = "utf-8"
    main_window.clear_code_result = lambda: None
    return main_window


def _finished(main_window) -> str:
    """Wait for the run in the newest run window to end; return what the window shows."""
    run_window = main_window.current_run_code_window[-1]
    deadline = QDeadlineTimer(60_000)
    # The manager lets go of the child once its output is in, and calls what follows the run in the same turn
    while run_window.runner.process is not None and not deadline.hasExpired():
        QApplication.processEvents()
    assert run_window.runner.process is None, "the run did not end"
    return run_window.code_result.toPlainText()


def _workflow(tmp_path, text: str) -> str:
    file = tmp_path / "run.yml"
    file.write_text(text, encoding="utf-8")
    return str(file)


def test_the_report_of_a_run_is_opened_in_the_viewer(window, tmp_path):
    manager.start_test_pioneer_run_with_report(
        window, _workflow(tmp_path, _PASSES), lambda report: open_report(window, report))

    shown = _finished(window)

    viewer = window.tab_widget.currentWidget()
    assert isinstance(viewer, ReportViewerGUI), shown
    (report,) = viewer.reports()
    assert report.status is Status.PASSED
    assert (tmp_path / "report" / "testpioneer-report.html").is_file()


def test_the_next_runs_report_joins_the_first_in_the_same_tab(window, tmp_path):
    for _run in range(2):
        manager.start_test_pioneer_run_with_report(
            window, _workflow(tmp_path, _PASSES), lambda report: open_report(window, report))
        _finished(window)

    assert window.tab_widget.count() == 1
    assert len(window.tab_widget.widget(0).reports()) == 2


def test_an_earlier_runs_report_is_not_shown_for_a_run_that_wrote_none(window, tmp_path):
    (tmp_path / "report").mkdir()
    (tmp_path / "report" / "testpioneer-junit.xml").write_text("<testsuites/>", encoding="utf-8")
    opened: list = []

    manager.start_test_pioneer_run_with_report(window, str(tmp_path / "gone.yml"), opened.append)

    assert "without writing a report" in _finished(window)
    assert opened == []


def test_checking_a_workflow_says_where_it_is_wrong_and_runs_nothing(window, tmp_path):
    manager.start_test_pioneer_validation(window, _workflow(tmp_path, _IS_NOT_VALID))

    shown = _finished(window)

    assert "run.yml:4:" in shown
    assert "1 error(s)" in shown
    assert not (tmp_path / "report").exists()
