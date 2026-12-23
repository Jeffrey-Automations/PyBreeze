from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QFileDialog, QMessageBox
from je_editor import language_wrapper
from test_pioneer import create_template_dir

from pybreeze.extend.process_executor.test_pioneer.test_pioneer_process_manager import (
    init_and_start_test_pioneer_process, start_test_pioneer_run_with_report, start_test_pioneer_validation,
)
from pybreeze.pybreeze_ui.menu.automation_menu.automation_menu_factory import HelpLink, add_help_menu
from pybreeze.pybreeze_ui.plain_text import as_text
from pybreeze.pybreeze_ui.report_gui.open_report import open_report
from pybreeze.utils.language_service.workflow_schema import WORKFLOW_SUFFIXES
from pybreeze.utils.logging.logger import pybreeze_logger

if TYPE_CHECKING:
    from pybreeze.pybreeze_ui.editor_main.main_ui import PyBreezeMainWindow


_YAML_FILTER = "YAML ({})".format(" ".join(f"*{suffix}" for suffix in WORKFLOW_SUFFIXES))
# Where TestPioneer puts its template, under the project directory
_TEMPLATE_DIR = ".TestPioneer"
# Its README is its manual: the readthedocs site it links to is not built
_HELP_LINKS = (
    HelpLink("https://github.com/Integration-Automation/TestPioneer",
             "test_pioneer_github_label", "test_pioneer_github_tab_label"),
)


def set_test_pioneer_menu(ui_we_want_to_set: PyBreezeMainWindow):
    """
    Build menu include Test Pioneer feature.
    :param ui_we_want_to_set: main window to add menu.
    :return: None
    """
    ui_we_want_to_set.test_pioneer_menu = ui_we_want_to_set.automation_menu.addMenu(
        language_wrapper.language_word_dict.get("test_pioneer_label"))
    # Create test pioneer template
    ui_we_want_to_set.create_template_action = QAction(
        language_wrapper.language_word_dict.get("test_pioneer_create_template_label"))
    ui_we_want_to_set.create_template_action.triggered.connect(
        lambda: create_template(ui_we_want_to_set)
    )
    ui_we_want_to_set.test_pioneer_menu.addAction(
        ui_we_want_to_set.create_template_action
    )
    for attribute, label_key, start in _WORKFLOW_ACTIONS:
        action = QAction(language_wrapper.language_word_dict.get(label_key))
        action.triggered.connect(
            lambda checked=False, start_it=start: start_chosen_workflow(ui_we_want_to_set, start_it))
        # Kept on the window: a menu does not own the actions added to it
        setattr(ui_we_want_to_set, attribute, action)
        ui_we_want_to_set.test_pioneer_menu.addAction(action)
    add_help_menu(ui_we_want_to_set, ui_we_want_to_set.test_pioneer_menu, _HELP_LINKS)


def create_template(ui_we_want_to_set: PyBreezeMainWindow) -> None:
    """Create TestPioneer's template in the project directory, asking before replacing one.

    TestPioneer rewrites ``.TestPioneer/.TestPioneer.yml`` whenever the folder
    exists, so a second click used to wipe an edited template without a word.
    The project directory is the IDE's working directory, falling back to the
    process's, and a failure to write is reported rather than raised from the
    menu slot.
    """
    word = language_wrapper.language_word_dict
    title = word.get("test_pioneer_create_template_label")
    project = Path(getattr(ui_we_want_to_set, "working_dir", None) or Path.cwd())
    template = project / _TEMPLATE_DIR / f"{_TEMPLATE_DIR}.yml"
    if template.exists():
        reply = QMessageBox.question(
            ui_we_want_to_set, title,
            as_text(word.get("test_pioneer_template_exists").format(path=template)),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if reply != QMessageBox.StandardButton.Yes:
            return
    try:
        create_template_dir(project_path=str(project), parent_name=_TEMPLATE_DIR)
    except Exception as error:  # noqa: BLE001 — TestPioneer raises its unexported ProjectException (a bare Exception subclass) for a write it could not make; it is logged and reported
        pybreeze_logger.error("TestPioneer template not created in %s: %r", project, error)
        QMessageBox.warning(
            ui_we_want_to_set, title,
            as_text(word.get("test_pioneer_template_failed").format(path=template, error=error)))
        return
    QMessageBox.information(
        ui_we_want_to_set, title, as_text(word.get("test_pioneer_template_created").format(path=template)))


def _run_with_report(ui_we_want_to_set: PyBreezeMainWindow, file_path: str) -> None:
    start_test_pioneer_run_with_report(
        ui_we_want_to_set, file_path, lambda report: open_report(ui_we_want_to_set, report))


# What can be done with a workflow: the window attribute that keeps the entry alive, its label, what it starts
_WORKFLOW_ACTIONS: tuple[tuple[str, str, Callable[[PyBreezeMainWindow, str], None]], ...] = (
    ("run_yaml_action", "test_pioneer_run_yaml", init_and_start_test_pioneer_process),
    ("run_yaml_with_report_action", "test_pioneer_run_yaml_with_report", _run_with_report),
    ("validate_yaml_action", "test_pioneer_validate_yaml", start_test_pioneer_validation),
)


def start_chosen_workflow(
        ui_we_want_to_set: PyBreezeMainWindow, start: Callable[[PyBreezeMainWindow, str], None]) -> None:
    """Ask for a TestPioneer YAML file and give it to *start*, or say why it cannot be taken."""
    # getOpenFileName is static: the filter has to be passed to it, not set on
    # a dialog instance that is never shown. It returns (filename,
    # selected_filter); the tuple is always truthy, so check the filename -- an
    # empty one means the user cancelled.
    file_path = QFileDialog.getOpenFileName(
        ui_we_want_to_set, filter=_YAML_FILTER)[0]
    show_messagebox = False
    if file_path:
        if Path(file_path).is_file() and Path(file_path).suffix.lower() in WORKFLOW_SUFFIXES:
            start(ui_we_want_to_set, file_path)
        else:
            show_messagebox = True
    if show_messagebox:
        messagebox = QMessageBox(ui_we_want_to_set)
        messagebox.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        messagebox.setWindowTitle(language_wrapper.language_word_dict.get("test_pioneer_not_choose_yaml"))
        messagebox.setText(language_wrapper.language_word_dict.get("test_pioneer_not_choose_yaml"))
        messagebox.exec()
