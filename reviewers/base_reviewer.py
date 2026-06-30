"""Base class for all static-analysis reviewers.

Every concrete reviewer (pylint, flake8, radon, bandit, eslint, cppcheck)
inherits from :class:`BaseReviewer`. This gives us a consistent interface
so the orchestrator can run any reviewer the same way, and provides shared
helpers for writing code to a temporary file and running shell commands.
"""

from __future__ import annotations

import abc
import os
import shutil
import subprocess
import tempfile

from models.schemas import Issue
from utils.logger import get_logger

logger = get_logger(__name__)


class BaseReviewer(abc.ABC):
    """Abstract base for a single static-analysis tool."""

    #: Human-readable tool name, e.g. "pylint".
    name: str = "base"

    #: The executable that must exist on PATH for this reviewer to run.
    executable: str = ""

    #: File extension to use when writing the temp file, e.g. ".py".
    suffix: str = ".txt"

    def is_available(self) -> bool:
        """Return True if the underlying tool is installed on this system."""
        if not self.executable:
            return False
        return shutil.which(self.executable) is not None

    @abc.abstractmethod
    def analyze(self, code: str) -> list[Issue]:
        """Analyse the given code and return a list of issues.

        Concrete subclasses implement the tool-specific logic here.
        """
        raise NotImplementedError

    # ---- shared helpers --------------------------------------------

    def _write_temp(self, code: str) -> str:
        """Write code to a temporary file and return its path.

        The caller is responsible for deleting the file (see ``_cleanup``).
        """
        fd, path = tempfile.mkstemp(suffix=self.suffix)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(code)
        return path

    def _cleanup(self, path: str) -> None:
        """Delete a temporary file, ignoring errors."""
        try:
            os.remove(path)
        except OSError:
            pass

    def _run(self, command: list[str], timeout: int = 30) -> tuple[str, str, int]:
        """Run a shell command safely and capture its output.

        Args:
            command: Command and arguments as a list (never a shell string).
            timeout: Seconds before the command is killed.

        Returns:
            Tuple of ``(stdout, stderr, return_code)``. On timeout or error
            the return code is non-zero and output may be empty.
        """
        try:
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
            return result.stdout, result.stderr, result.returncode
        except subprocess.TimeoutExpired:
            logger.warning("%s timed out after %ss", self.name, timeout)
            return "", "timeout", -1
        except Exception as exc:  # noqa: BLE001 - we never want a tool to crash the app
            logger.error("%s failed to run: %s", self.name, exc)
            return "", str(exc), -1

    def safe_analyze(self, code: str) -> list[Issue]:
        """Run :meth:`analyze` but never raise — return [] on any failure.

        The orchestrator uses this so one broken tool cannot break a review.
        """
        if not self.is_available():
            logger.info("%s not available; skipping.", self.name)
            return []
        try:
            return self.analyze(code)
        except Exception as exc:  # noqa: BLE001
            logger.error("%s analysis error: %s", self.name, exc)
            return []
