"""Run an installed framework in the interpreter that runs the scripts, to ask it about itself.

The one way the language service reaches a framework: a child process with a
fixed argument list and a time limit, started from the interpreter's own folder
so that the project the IDE has open is not on its import path. What goes wrong
is a :class:`LanguageServiceException` that names no path.
"""
from __future__ import annotations

import shutil
import subprocess  # nosec B404 — a fixed argument list, never a shell
import sys
from pathlib import Path

from pybreeze.utils.exception.exception_tags import (
    language_probe_failed_error,
    language_probe_no_interpreter_error,
    language_probe_not_installed_error,
    language_probe_timeout_error,
)
from pybreeze.utils.exception.exceptions import LanguageServiceException
from pybreeze.utils.logging.logger import pybreeze_logger
from pybreeze.utils.packaged_build import is_packaged
from pybreeze.utils.subprocess_util import no_window_creationflags, utf8_subprocess_env

# How much of what the child wrote to stderr is logged when it fails
_LOGGED_STDERR_CHARACTERS = 2000


def script_interpreter(framework: str, interpreter: str | None) -> str:
    """The Python to ask *framework* with: *interpreter*, or the IDE's own when not given.

    :raises LanguageServiceException: when there is none. A packaged build's own
        executable is the IDE, not a Python: started with a framework's
        arguments it would open another IDE
    """
    if interpreter is None and is_packaged():
        raise LanguageServiceException(language_probe_no_interpreter_error.format(framework=framework))
    wanted = interpreter or sys.executable
    return shutil.which(wanted) or wanted


def ask_in_child(
        framework: str, command: list[str], timeout_seconds: float,
        sent: str = "") -> subprocess.CompletedProcess[bytes]:
    """Run *command*, which asks *framework* something, and return what became of it.

    :param framework: the framework, by its import name
    :param command: the argument list; its first is the interpreter
    :param timeout_seconds: how long the framework may take
    :param sent: what the child reads on its standard input
    :raises LanguageServiceException: when it cannot be started or takes too long
    """
    try:
        return subprocess.run(  # nosec B603  # nosemgrep — fixed argument list, no shell
            command, input=sent.encode("utf-8", errors="replace"), capture_output=True, shell=False,
            timeout=timeout_seconds, env=utf8_subprocess_env(), cwd=Path(command[0]).resolve().parent,
            creationflags=no_window_creationflags(), check=False)
    except subprocess.TimeoutExpired:
        raise LanguageServiceException(language_probe_timeout_error.format(
            framework=framework, seconds=round(timeout_seconds))) from None
    except OSError as error:
        pybreeze_logger.info("framework_process.py %s could not be started: %r", command[0], error)
        raise LanguageServiceException(language_probe_failed_error.format(
            framework=framework, reason=type(error).__name__)) from error


def no_answer(framework: str, stderr: bytes) -> LanguageServiceException:
    """Why the child gave no answer, from what it wrote to *stderr*.

    Only the exception's name is kept for the user: its message can carry a
    path. The rest goes to the log.
    """
    text = stderr.decode("utf-8", errors="replace")
    pybreeze_logger.info(
        "framework_process.py %s gave no answer: %s", framework, text[-_LOGGED_STDERR_CHARACTERS:])
    last_line = next((line for line in reversed(text.splitlines()) if line.strip()), "")
    # An import names the module in quotes, ``python -m`` without them
    if f"No module named {framework}" in last_line.replace("'", ""):
        return LanguageServiceException(language_probe_not_installed_error.format(framework=framework))
    reason = last_line.split(":", 1)[0].strip() or "no answer"
    return LanguageServiceException(language_probe_failed_error.format(framework=framework, reason=reason))
