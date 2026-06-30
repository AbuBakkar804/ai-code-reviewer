"""AI Code Reviewer — Streamlit frontend.

Run with:
    streamlit run app.py

This single page provides:
  * a sidebar for uploads, provider settings and navigation,
  * a code editor + Analyze button,
  * AI + static-analysis results with scores, charts and issues,
  * a side-by-side original/fixed comparison,
  * Markdown / PDF export and copy,
  * a dashboard and review history backed by SQLite.

The heavy lifting happens in the backend; this file is mostly presentation.
"""

from __future__ import annotations

import io
import os
import tempfile
import zipfile

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from config import settings
from frontend import api_client
from models.schemas import ReviewResult
from services.exporter import to_markdown, to_pdf
from utils.language_detector import detect_language, pygments_alias

# --------------------------------------------------------------------------
# Page configuration
# --------------------------------------------------------------------------
st.set_page_config(
    page_title="AI Code Reviewer",
    page_icon="🧑‍💻",
    layout="wide",
    initial_sidebar_state="expanded",
)

# File extensions we accept for upload (matches the backend's detectors).
ACCEPTED_EXTENSIONS = ["py", "c", "cpp", "cc", "h", "hpp", "java", "js", "html", "css", "zip"]

# Colours used for severity badges (also drives the dark theme accents).
SEVERITY_COLORS = {
    "critical": "#ef4444",
    "warning": "#f59e0b",
    "suggestion": "#06b6d4",
    "style": "#818cf8",
}


# --------------------------------------------------------------------------
# Styling — a compact dark theme applied via injected CSS.
# --------------------------------------------------------------------------
def inject_css(dark: bool) -> None:
    """Inject theme CSS. Streamlit has no native runtime theme switch."""
    if dark:
        bg, panel, text, sub, border = "#0d1117", "#161b22", "#e6edf3", "#8b949e", "#30363d"
    else:
        bg, panel, text, sub, border = "#ffffff", "#f6f8fa", "#1f2328", "#57606a", "#d0d7de"

    st.markdown(
        f"""
        <style>
        .stApp {{ background: {bg}; color: {text}; }}
        section[data-testid="stSidebar"] {{ background: {panel}; }}
        .panel {{
            background: {panel}; border: 1px solid {border};
            border-radius: 12px; padding: 16px; margin-bottom: 14px;
        }}
        .muted {{ color: {sub}; font-size: 0.85rem; }}
        .badge {{
            display: inline-block; padding: 2px 8px; border-radius: 6px;
            font-size: 0.72rem; font-weight: 700; text-transform: uppercase;
            color: #fff; margin-right: 6px;
        }}
        .issue-card {{
            background: {panel}; border: 1px solid {border};
            border-left-width: 3px; border-radius: 8px;
            padding: 12px 14px; margin-bottom: 10px;
        }}
        .metric-big {{ font-size: 2rem; font-weight: 800; }}
        </style>
        """,
        unsafe_allow_html=True,
    )


# --------------------------------------------------------------------------
# Session state initialisation
# --------------------------------------------------------------------------
def init_state() -> None:
    """Create session-state keys on first run."""
    defaults = {
        "dark_mode": True,
        "review": None,        # dict from the backend
        "review_filename": "",
        "code_input": "",
        "page": "Review",
    }
    for key, value in defaults.items():
        st.session_state.setdefault(key, value)


# --------------------------------------------------------------------------
# Charts
# --------------------------------------------------------------------------
def score_radar(scores: dict) -> go.Figure:
    """Radar chart visualising the five quality scores."""
    labels = ["Overall", "Readability", "Maintainability", "Security", "Performance"]
    values = [
        scores.get("overall", 0),
        scores.get("readability", 0),
        scores.get("maintainability", 0),
        scores.get("security", 0),
        scores.get("performance", 0),
    ]
    fig = go.Figure(
        go.Scatterpolar(
            r=values + [values[0]],
            theta=labels + [labels[0]],
            fill="toself",
            line=dict(color="#7c3aed"),
        )
    )
    fig.update_layout(
        polar=dict(radialaxis=dict(visible=True, range=[0, 100])),
        showlegend=False,
        margin=dict(l=30, r=30, t=20, b=20),
        height=300,
        paper_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#8b949e"),
    )
    return fig


def severity_bar(counts: dict) -> go.Figure:
    """Bar chart of issue counts grouped by severity."""
    order = ["critical", "warning", "suggestion", "style"]
    labels = [s.capitalize() for s in order]
    values = [counts.get(s, 0) for s in order]
    fig = go.Figure(
        go.Bar(
            x=labels,
            y=values,
            marker_color=[SEVERITY_COLORS[s] for s in order],
        )
    )
    fig.update_layout(
        margin=dict(l=20, r=20, t=20, b=20),
        height=300,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#8b949e"),
    )
    return fig


# --------------------------------------------------------------------------
# Result rendering
# --------------------------------------------------------------------------
def render_result(review: dict, filename: str) -> None:
    """Render a full review result (scores, issues, fixed code, exports)."""
    scores = review.get("scores", {})

    # --- Top metrics row -------------------------------------------------
    cols = st.columns(5)
    metric_items = [
        ("Overall", scores.get("overall", 0)),
        ("Readability", scores.get("readability", 0)),
        ("Maintainability", scores.get("maintainability", 0)),
        ("Security", scores.get("security", 0)),
        ("Performance", scores.get("performance", 0)),
    ]
    for col, (label, value) in zip(cols, metric_items):
        col.metric(label, f"{value}/100")

    # --- Summary ---------------------------------------------------------
    st.markdown(f"<div class='panel'>{review.get('summary','')}</div>", unsafe_allow_html=True)
    if review.get("static_tools_used"):
        st.markdown(
            f"<span class='muted'>Static tools used: "
            f"{', '.join(review['static_tools_used'])}</span>",
            unsafe_allow_html=True,
        )

    # --- Charts ----------------------------------------------------------
    chart_left, chart_right = st.columns(2)
    with chart_left:
        st.plotly_chart(score_radar(scores), use_container_width=True)
    with chart_right:
        counts: dict[str, int] = {}
        for issue in review.get("issues", []):
            sev = issue.get("severity", "suggestion")
            counts[sev] = counts.get(sev, 0) + 1
        st.plotly_chart(severity_bar(counts), use_container_width=True)

    # --- Positives -------------------------------------------------------
    if review.get("positives"):
        st.subheader("✅ What the code does well")
        for item in review["positives"]:
            st.markdown(f"- {item}")

    # --- Tabs: issues / fixed / diff / export ----------------------------
    tab_issues, tab_fixed, tab_diff, tab_export = st.tabs(
        ["🐞 Issues", "🛠️ Fixed code", "🔀 Compare", "📤 Export"]
    )

    with tab_issues:
        render_issues(review.get("issues", []))

    with tab_fixed:
        fixed = review.get("fixed_code", "")
        if fixed:
            st.code(fixed, language=pygments_alias(review.get("language", "")))
            st.caption("Use the copy icon in the top-right of the code block.")
        else:
            st.info("The AI did not return a separate fixed version.")

    with tab_diff:
        render_diff(st.session_state.get("code_input", ""), review.get("fixed_code", ""),
                    review.get("language", ""))

    with tab_export:
        render_export(review, filename)


def render_issues(issues: list[dict]) -> None:
    """Render issue cards with a live search box."""
    if not issues:
        st.success("No issues found — great job!")
        return

    query = st.text_input("🔍 Search issues", "", key="issue_search").strip().lower()

    shown = 0
    for issue in issues:
        haystack = " ".join(
            [issue.get("title", ""), issue.get("why", ""), issue.get("how_to_fix", "")]
        ).lower()
        if query and query not in haystack:
            continue
        shown += 1
        color = SEVERITY_COLORS.get(issue.get("severity", "suggestion"), "#818cf8")
        line = f" · line {issue['line']}" if issue.get("line") else ""
        src = f" · {issue['source']}" if issue.get("source") else ""
        st.markdown(
            f"""
            <div class='issue-card' style='border-left-color:{color};'>
              <span class='badge' style='background:{color};'>{issue.get('severity','')}</span>
              <b>{issue.get('title','')}</b>
              <span class='muted'>{issue.get('category','')}{line}{src}</span>
              <div style='margin-top:8px;'><b>Why:</b> {issue.get('why','')}</div>
              <div style='margin-top:4px;'><b>Fix:</b> {issue.get('how_to_fix','')}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if issue.get("snippet"):
            st.code(issue["snippet"])

    if query and shown == 0:
        st.warning("No issues match your search.")


def render_diff(original: str, fixed: str, language: str) -> None:
    """Show original vs fixed code side by side."""
    if not fixed:
        st.info("No fixed code available to compare.")
        return
    left, right = st.columns(2)
    with left:
        st.caption("Original")
        st.code(original or "", language=pygments_alias(language))
    with right:
        st.caption("Fixed")
        st.code(fixed, language=pygments_alias(language))


def render_export(review: dict, filename: str) -> None:
    """Provide Markdown and PDF download buttons."""
    result = ReviewResult.model_validate(review)
    base = os.path.splitext(filename)[0] or "review"

    md = to_markdown(result, filename=base)
    st.download_button(
        "⬇️ Download Markdown",
        data=md,
        file_name=f"{base}_review.md",
        mime="text/markdown",
    )

    # PDF is written to a temp file then read back as bytes.
    tmp = os.path.join(tempfile.gettempdir(), f"{base}_review.pdf")
    to_pdf(result, tmp, filename=base)
    with open(tmp, "rb") as handle:
        st.download_button(
            "⬇️ Download PDF",
            data=handle.read(),
            file_name=f"{base}_review.pdf",
            mime="application/pdf",
        )


# --------------------------------------------------------------------------
# Pages
# --------------------------------------------------------------------------
def page_review() -> None:
    """The main review page: editor + analysis."""
    st.title("🧑‍💻 AI Code Reviewer")
    st.caption("Paste or upload code. The AI plus static analysers review it together.")

    code = st.text_area(
        "Code editor",
        value=st.session_state.get("code_input", ""),
        height=320,
        key="code_input",
        placeholder="Paste your code here…",
    )

    detected = detect_language(code) if code.strip() else "—"
    left, right = st.columns([3, 1])
    left.markdown(f"<span class='muted'>Detected language: <b>{detected}</b></span>",
                  unsafe_allow_html=True)
    analyze = right.button("🚀 Analyze", use_container_width=True, type="primary")

    if analyze:
        if not code.strip():
            st.error("Please paste or upload some code first.")
            return
        run_analysis(code, st.session_state.get("review_filename", "snippet"))

    # Show the last result (if any) below the editor.
    if st.session_state.get("review"):
        st.divider()
        render_result(st.session_state["review"], st.session_state["review_filename"])


def run_analysis(code: str, filename: str) -> None:
    """Call the backend with a progress bar and store the result."""
    progress = st.progress(0, text="Starting review…")
    try:
        progress.progress(25, text="Running static analysis & sending to AI…")
        review = api_client.request_review(code, filename=filename, language="auto")
        progress.progress(90, text="Formatting results…")
        st.session_state["review"] = review
        st.session_state["review_filename"] = filename
        progress.progress(100, text="Done!")
    except RuntimeError as exc:
        progress.empty()
        st.error(f"Review failed: {exc}")
        return
    progress.empty()
    st.success("Review complete.")


def page_dashboard() -> None:
    """Dashboard with aggregate statistics and recent reviews."""
    st.title("📊 Dashboard")
    stats = api_client.get_dashboard()

    c1, c2, c3 = st.columns(3)
    c1.metric("Total reviews", stats.get("total_reviews", 0))
    c2.metric("Average score", stats.get("average_score", 0.0))
    c3.metric("Top language", stats.get("most_reviewed_language", "—"))

    breakdown = stats.get("language_breakdown", {})
    if breakdown:
        st.subheader("Reviews by language")
        fig = go.Figure(go.Pie(labels=list(breakdown.keys()), values=list(breakdown.values()), hole=0.45))
        fig.update_layout(height=320, paper_bgcolor="rgba(0,0,0,0)", font=dict(color="#8b949e"))
        st.plotly_chart(fig, use_container_width=True)

    recent = stats.get("recent", [])
    if recent:
        st.subheader("Recent reviews")
        df = pd.DataFrame(recent)
        df = df.rename(columns={
            "created_at": "When", "filename": "File", "language": "Language",
            "overall_score": "Score", "issue_count": "Issues",
        })
        st.dataframe(df.drop(columns=["id"], errors="ignore"), use_container_width=True)
    else:
        st.info("No reviews yet. Analyze some code to populate the dashboard.")


# --------------------------------------------------------------------------
# Sidebar
# --------------------------------------------------------------------------
def render_sidebar() -> None:
    """Render the sidebar: navigation, uploads, settings."""
    with st.sidebar:
        st.header("AI Code Reviewer")

        st.session_state["page"] = st.radio("Navigate", ["Review", "Dashboard"], index=0)

        st.session_state["dark_mode"] = st.toggle(
            "🌙 Dark mode", value=st.session_state.get("dark_mode", True)
        )

        st.divider()
        st.subheader("📁 Upload code")
        uploaded = st.file_uploader(
            "Single file or .zip",
            type=ACCEPTED_EXTENSIONS,
            accept_multiple_files=True,
        )
        if uploaded:
            handle_uploads(uploaded)

        st.divider()
        st.subheader("⚙️ Provider")
        health = api_client.check_health()
        if health is None:
            st.error("Backend not reachable. Start it with:\n\n`uvicorn backend.main:app`")
        else:
            st.success(f"Connected · {health.get('provider')} / {health.get('model')}")
            if not health.get("api_key_set"):
                st.warning("No API key set. Add LLM_API_KEY to your .env file.")
        st.caption("Provider, model and key are configured in the .env file.")


def handle_uploads(files: list) -> None:
    """Load uploaded file(s) into the editor; expand ZIPs."""
    # Take the first usable file/ZIP for the editor (multi-file review is
    # done by uploading several and analyzing one at a time).
    for file in files:
        name = file.name
        if name.lower().endswith(".zip"):
            extract_first_code_file(file)
            return
        try:
            content = file.read().decode("utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            st.sidebar.error(f"Could not read {name}.")
            continue
        st.session_state["code_input"] = content
        st.session_state["review_filename"] = name
        st.sidebar.success(f"Loaded {name} into the editor.")
        return


def extract_first_code_file(zip_file) -> None:
    """Open a ZIP and load the first recognised code file into the editor."""
    try:
        with zipfile.ZipFile(io.BytesIO(zip_file.read())) as archive:
            names = [n for n in archive.namelist() if not n.endswith("/")]
            code_files = [
                n for n in names
                if os.path.splitext(n)[1].lstrip(".") in ACCEPTED_EXTENSIONS
                and not n.endswith(".zip")
            ]
            if not code_files:
                st.sidebar.error("No supported code files found in the ZIP.")
                return
            chosen = code_files[0]
            content = archive.read(chosen).decode("utf-8", errors="replace")
            st.session_state["code_input"] = content
            st.session_state["review_filename"] = os.path.basename(chosen)
            st.sidebar.success(
                f"Loaded {chosen} from ZIP ({len(code_files)} code file(s) found)."
            )
    except zipfile.BadZipFile:
        st.sidebar.error("That file is not a valid ZIP archive.")


# --------------------------------------------------------------------------
# Entry point
# --------------------------------------------------------------------------
def main() -> None:
    """Application entry point."""
    init_state()
    inject_css(st.session_state["dark_mode"])
    render_sidebar()

    if st.session_state["page"] == "Dashboard":
        page_dashboard()
    else:
        page_review()


if __name__ == "__main__":
    main()
