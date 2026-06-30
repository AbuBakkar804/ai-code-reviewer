"""Export a review to Markdown or PDF.

* Markdown is generated as a plain string (easy to copy or save).
* PDF is generated with ``fpdf2`` — a pure-Python library with no system
  dependencies, so it works on any machine without extra setup.
"""

from __future__ import annotations

from fpdf import FPDF
from fpdf.enums import XPos, YPos

from models.schemas import ReviewResult

# Effective text width on an A4 page with default 10mm side margins.
_EPW = 190


def to_markdown(result: ReviewResult, filename: str = "review") -> str:
    """Render a :class:`ReviewResult` as a Markdown document string."""
    lines: list[str] = []
    lines.append(f"# AI Code Review — {filename}")
    lines.append("")
    lines.append(f"**Language:** {result.language}")
    lines.append("")

    # Scores
    s = result.scores
    lines.append("## Scores")
    lines.append("")
    lines.append("| Metric | Score |")
    lines.append("| --- | --- |")
    lines.append(f"| Overall | {s.overall}/100 |")
    lines.append(f"| Readability | {s.readability}/100 |")
    lines.append(f"| Maintainability | {s.maintainability}/100 |")
    lines.append(f"| Security | {s.security}/100 |")
    lines.append(f"| Performance | {s.performance}/100 |")
    lines.append("")

    # Summary
    lines.append("## Summary")
    lines.append("")
    lines.append(result.summary or "_No summary provided._")
    lines.append("")

    # Positives
    if result.positives:
        lines.append("## What the code does well")
        lines.append("")
        for item in result.positives:
            lines.append(f"- {item}")
        lines.append("")

    # Issues
    lines.append(f"## Issues ({len(result.issues)})")
    lines.append("")
    for i, issue in enumerate(result.issues, start=1):
        lines.append(
            f"### {i}. {issue.title}  "
            f"`{issue.severity.value}` · `{issue.category.value}`"
            + (f" · line {issue.line}" if issue.line else "")
            + (f" · _{issue.source}_" if issue.source else "")
        )
        if issue.why:
            lines.append(f"**Why:** {issue.why}")
        if issue.how_to_fix:
            lines.append(f"**Fix:** {issue.how_to_fix}")
        if issue.snippet:
            lines.append("")
            lines.append("```")
            lines.append(issue.snippet)
            lines.append("```")
        lines.append("")

    # Fixed code
    if result.fixed_code:
        lines.append("## Corrected code")
        lines.append("")
        lines.append("```" + result.language.lower())
        lines.append(result.fixed_code)
        lines.append("```")
        lines.append("")

    if result.static_tools_used:
        lines.append(f"_Static tools used: {', '.join(result.static_tools_used)}_")

    return "\n".join(lines)


class _ReviewPDF(FPDF):
    """Small FPDF subclass with a consistent header/footer."""

    def header(self) -> None:  # noqa: D401 - fpdf hook
        self.set_font("Helvetica", "B", 14)
        self.set_text_color(40, 40, 40)
        self.cell(0, 10, "AI Code Review", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_draw_color(200, 200, 200)
        self.line(10, 22, 200, 22)
        self.ln(4)

    def footer(self) -> None:  # noqa: D401 - fpdf hook
        self.set_y(-15)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(150, 150, 150)
        self.cell(0, 10, f"Page {self.page_no()}", align="C")


def _safe(text: str) -> str:
    """Make text safe for the default PDF font (latin-1 only)."""
    return text.encode("latin-1", "replace").decode("latin-1")


def to_pdf(result: ReviewResult, output_path: str, filename: str = "review") -> str:
    """Write the review to a PDF file and return its path."""
    pdf = _ReviewPDF()
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.add_page()

    # Title block
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 8, _safe(f"File: {filename}"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_font("Helvetica", "", 11)
    pdf.cell(0, 7, _safe(f"Language: {result.language}"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(2)

    # Scores
    s = result.scores
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 7, "Scores", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_font("Helvetica", "", 10)
    for label, value in [
        ("Overall", s.overall),
        ("Readability", s.readability),
        ("Maintainability", s.maintainability),
        ("Security", s.security),
        ("Performance", s.performance),
    ]:
        pdf.cell(0, 6, _safe(f"  - {label}: {value}/100"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(2)

    # Summary
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 7, "Summary", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_font("Helvetica", "", 10)
    pdf.multi_cell(_EPW, 6, _safe(result.summary or "No summary provided."))
    pdf.ln(2)

    # Positives
    if result.positives:
        pdf.set_font("Helvetica", "B", 11)
        pdf.cell(0, 7, "What the code does well", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.set_font("Helvetica", "", 10)
        for item in result.positives:
            pdf.multi_cell(_EPW, 6, _safe(f"  + {item}"))
        pdf.ln(2)

    # Issues
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 7, _safe(f"Issues ({len(result.issues)})"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    for i, issue in enumerate(result.issues, start=1):
        pdf.set_font("Helvetica", "B", 10)
        header = f"{i}. {issue.title} [{issue.severity.value}/{issue.category.value}]"
        if issue.line:
            header += f" line {issue.line}"
        pdf.multi_cell(_EPW, 6, _safe(header))
        pdf.set_font("Helvetica", "", 9)
        if issue.why:
            pdf.multi_cell(_EPW, 5, _safe(f"Why: {issue.why}"))
        if issue.how_to_fix:
            pdf.multi_cell(_EPW, 5, _safe(f"Fix: {issue.how_to_fix}"))
        pdf.ln(1)

    pdf.output(output_path)
    return output_path
