"""Colour the keys of TestPioneer workflows, as the installed TestPioneer names them.

The keys were a list kept here by hand, and a key a TestPioneer release added
stayed plain. They are asked for in a child process
(``utils/language_service/workflow_probe.py``), which takes about half a second:
on a thread of its own, so nothing waits for it. Until it answers, or when it
cannot, a YAML file is shown without them.
"""
from __future__ import annotations

import threading
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, Signal
from je_editor import EditorWidget, register_programming_language

from pybreeze.utils.exception.exceptions import LanguageServiceException
from pybreeze.utils.language_service.workflow_probe import read_workflow_schema
from pybreeze.utils.language_service.workflow_schema import TEST_PIONEER, WORKFLOW_SUFFIXES
from pybreeze.utils.logging.logger import pybreeze_logger

if TYPE_CHECKING:
    from pybreeze.pybreeze_ui.editor_main.main_ui import PyBreezeMainWindow

# A key into JEditor's theme colours (see syntax_extend.py): orange
YAML_KEYWORD_COLOUR = "diff_modified_marker_color"


class WorkflowKeywords(QObject):
    """Asks for the keys and has the editors colour them.

    :param main_window: the window whose editors show workflows; the object is its child
    """

    # The interpreter that was asked, and the keys
    _answered = Signal(object, object)

    def __init__(self, main_window: PyBreezeMainWindow) -> None:
        super().__init__(main_window)
        self._main_window = main_window
        self._asked: str | None = None
        self._answered.connect(self._colour)

    def ask(self, interpreter: str | None) -> None:
        """Ask the TestPioneer of *interpreter*, the Python that runs the workflows."""
        self._asked = interpreter
        # A plain thread and not a QThread: one still running as the interpreter
        # ends is left behind, where Qt would abort the process
        threading.Thread(target=self._read, args=(interpreter,), daemon=True).start()

    def _read(self, interpreter: str | None) -> None:
        try:
            words = read_workflow_schema(interpreter).words()
        except LanguageServiceException as error:
            pybreeze_logger.info("workflow_keywords.py keys not read: %s", error)
            return
        try:
            self._answered.emit(interpreter, words)
        except RuntimeError as error:
            pybreeze_logger.debug("workflow_keywords.py the window closed before the answer: %r", error)

    def _colour(self, interpreter: str | None, words: frozenset[str]) -> None:
        """Register *words* and colour the open workflows again, unless another interpreter was asked since."""
        if interpreter != self._asked:
            return
        register_workflow_keywords(words)
        tabs = self._main_window.tab_widget
        for index in range(tabs.count()):
            widget = tabs.widget(index)
            if isinstance(widget, EditorWidget) and Path(
                    str(widget.code_edit.current_file or "")).suffix.lower() in WORKFLOW_SUFFIXES:
                widget.code_edit.reset_highlighter()


def register_workflow_keywords(words: frozenset[str]) -> None:
    """Have JEditor's highlighter colour *words* in the files a workflow may be in."""
    for suffix in WORKFLOW_SUFFIXES:
        register_programming_language(
            suffix, {TEST_PIONEER: {"words": set(words), "color": YAML_KEYWORD_COLOUR}})
