"""Show a run's report file in the report viewer, in a tab of the main window."""
from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from je_editor import language_wrapper

from pybreeze.pybreeze_ui.report_gui.report_viewer_gui import ReportViewerGUI

if TYPE_CHECKING:
    from pybreeze.pybreeze_ui.editor_main.main_ui import PyBreezeMainWindow


def open_report(main_window: PyBreezeMainWindow, path: Path) -> ReportViewerGUI:
    """Open the report *path* beside the runs of the first report viewer tab, or in a new one, and bring it to the front."""
    tabs = main_window.tab_widget
    viewer = next((tabs.widget(index) for index in range(tabs.count())
                   if isinstance(tabs.widget(index), ReportViewerGUI)), None)
    if viewer is None:
        viewer = ReportViewerGUI()
        tabs.addTab(viewer, language_wrapper.language_word_dict.get("extend_tools_menu_report_viewer_tab_label"))
    viewer.open_files([str(path)])
    tabs.setCurrentWidget(viewer)
    return viewer
