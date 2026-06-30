"""Automatic programming-language detection.

Two strategies, tried in order:

1. **By file extension** — fast and reliable when a filename is available.
2. **By content** — uses Pygments' lexer guessing for pasted code.

Keeping detection in one module means both the backend and the static
analysers agree on what language a snippet is.
"""

from __future__ import annotations

import os

from pygments.lexers import guess_lexer
from pygments.util import ClassNotFound

# Map common file extensions to canonical language names.
EXTENSION_MAP: dict[str, str] = {
    ".py": "Python",
    ".c": "C",
    ".h": "C",
    ".cpp": "C++",
    ".cc": "C++",
    ".cxx": "C++",
    ".hpp": "C++",
    ".java": "Java",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".mjs": "JavaScript",
    ".ts": "TypeScript",
    ".html": "HTML",
    ".htm": "HTML",
    ".css": "CSS",
}

# Map a detected language to the short name Pygments uses for highlighting.
PYGMENTS_ALIAS: dict[str, str] = {
    "Python": "python",
    "C": "c",
    "C++": "cpp",
    "Java": "java",
    "JavaScript": "javascript",
    "TypeScript": "typescript",
    "HTML": "html",
    "CSS": "css",
}


def detect_from_filename(filename: str) -> str | None:
    """Return a language name based on the file extension, or None."""
    if not filename:
        return None
    _, ext = os.path.splitext(filename.lower())
    return EXTENSION_MAP.get(ext)


# Strong, language-specific signals checked before Pygments. Pygments can
# mis-guess very short snippets, so a few obvious keyword patterns first make
# detection far more reliable for typical pasted code.
_HEURISTICS: list[tuple[str, tuple[str, ...]]] = [
    ("Python", ("def ", "import ", "print(", "elif ", "self.", "__init__")),
    ("Java", ("public class ", "System.out.print", "public static void main")),
    ("C++", ("#include <iostream>", "std::", "cout <<", "using namespace std")),
    ("C", ("#include <stdio.h>", "printf(", "int main(")),
    ("JavaScript", ("const ", "let ", "=>", "console.log", "function ")),
    ("HTML", ("<!DOCTYPE", "<html", "<div", "</")),
    ("CSS", ("{", "}", ":", ";")),  # weak; only reached if nothing above hits
]


def _heuristic_language(code: str) -> str | None:
    """Return a language if obvious keyword signals are present, else None."""
    for language, needles in _HEURISTICS[:-1]:  # skip the weak CSS rule here
        if any(needle in code for needle in needles):
            return language
    return None


def detect_from_content(code: str) -> str:
    """Guess the language from raw code.

    Tries cheap keyword heuristics first (reliable for short snippets), then
    falls back to Pygments, and finally to ``"Python"`` as a last resort.
    """
    heuristic = _heuristic_language(code)
    if heuristic:
        return heuristic
    try:
        lexer = guess_lexer(code)
        name = lexer.name  # e.g. "Python", "C++", "JavaScript"
        # Normalise a few names Pygments reports differently.
        normalised = {
            "Python 3": "Python",
            "Python 2.x": "Python",
            "JavaScript+Lasso": "JavaScript",
        }.get(name, name)
        return normalised
    except ClassNotFound:
        return "Python"


def detect_language(code: str, filename: str = "") -> str:
    """Detect the language using filename first, then content.

    Args:
        code: The source code text.
        filename: Optional original filename.

    Returns:
        A human-readable language name such as ``"Python"`` or ``"C++"``.
    """
    by_name = detect_from_filename(filename)
    if by_name:
        return by_name
    return detect_from_content(code)


def pygments_alias(language: str) -> str:
    """Return the Pygments short code for a language (default 'text')."""
    return PYGMENTS_ALIAS.get(language, "text")
