"""Run, check and report TestPioneer workflows, each in a run window.

They go through the same task process manager as the other automation packages,
so a missing interpreter is reported in the run window rather than raised out
of the menu callback.
"""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from pybreeze.extend.process_executor.process_executor_utils import DEFAULT_PROGRAM_BUFFER, build_task_process
from pybreeze.extend.process_executor.run_notice import run_notice

if TYPE_CHECKING:
    from pybreeze.pybreeze_ui.editor_main.main_ui import PyBreezeMainWindow

_PACKAGE = "test_pioneer"
# Where a run with a report puts it, under the working folder: TestPioneer's own default
_REPORT_FOLDER = "report"
_REPORT_FORMATS = "json,html,junit"
# The one of its report files that the report viewer reads
_VIEWED_REPORT = "testpioneer-junit.xml"


def init_and_start_test_pioneer_process(
        ui_we_want_to_set: PyBreezeMainWindow, file_path: str,
        program_buffer: int = DEFAULT_PROGRAM_BUFFER) -> None:
    """Run ``python -m test_pioneer -e <yaml>`` in a new run window."""
    process = build_task_process(ui_we_want_to_set, program_buffer=program_buffer)
    process.start_module_process(_PACKAGE, ["-e", file_path], subject=Path(file_path).name)


def start_test_pioneer_validation(ui_we_want_to_set: PyBreezeMainWindow, file_path: str) -> None:
    """Check the workflow *file_path* without running a step; the run window lists what is wrong and where."""
    process = build_task_process(ui_we_want_to_set)
    process.start_module_process(_PACKAGE, ["validate", file_path], subject=Path(file_path).name)


def start_test_pioneer_run_with_report(
        ui_we_want_to_set: PyBreezeMainWindow, file_path: str, show_report: Callable[[Path], None]) -> None:
    """Run the workflow *file_path* and hand the report it wrote to *show_report*.

    The report goes to ``report`` in the working folder, whatever the workflow
    says, so that it can be found. A run that ended before it wrote one (it
    was stopped, or the workflow is not valid) says so in its window: the report
    there is an earlier run's, and is not shown as this one's.
    """
    folder = Path.cwd() / _REPORT_FOLDER
    report = folder / _VIEWED_REPORT
    before = _written_at(report)

    def show() -> None:
        if _written_at(report) in (None, before):
            process.main_window.append_output(run_notice("no_report"), is_error=True, own_line=True)
        else:
            show_report(report)

    process = build_task_process(ui_we_want_to_set, then=show)
    process.start_module_process(
        _PACKAGE, ["run", file_path, "--report_formats", _REPORT_FORMATS, "--report_path", str(folder)],
        subject=Path(file_path).name)


def _written_at(file: Path) -> int | None:
    """When *file* was last written, in nanoseconds; ``None`` when it is not there."""
    try:
        return file.stat().st_mtime_ns
    except OSError:
        return None
