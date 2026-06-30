# 🧑‍💻 AI Code Reviewer

An AI-powered code review tool that combines a **Large Language Model** with
**real static-analysis tools** (pylint, flake8, radon, bandit, ESLint,
cppcheck) to give detailed, beginner-friendly feedback on your source code.

Paste or upload code, and the app returns quality scores, a list of issues
explained with *why* and *how to fix*, a corrected version of the code, and
exportable reports — all in a clean Streamlit interface backed by a FastAPI
service and SQLite history.

> Built as a portfolio project to demonstrate full-stack Python, clean
> architecture, LLM integration, and tooling — suitable for internship CVs.

---

## ✨ Features

- **Paste or upload** code (`.py .c .cpp .java .js .html .css`) or a `.zip`
- **Automatic language detection**
- **AI review** producing:
  - Overall, readability, maintainability, security & performance scores
  - Bugs, logic mistakes, security issues, code smells, complexity notes
  - Naming, documentation, best-practice and refactoring suggestions
  - Positive aspects the code does well
  - *Why* each issue exists and *how* to fix it
  - A fully **corrected version** of the code
- **Static analysis** merged with the AI output (not LLM-only):
  - Python → pylint, flake8, radon, bandit
  - JavaScript → ESLint *(optional)*
  - C / C++ → cppcheck *(optional)*
- **Side-by-side** original vs fixed comparison
- **Syntax highlighting** and a **dark mode** toggle
- **Search** inside the review's issues
- **Export** as **PDF** or **Markdown**, and copy code with one click
- **Local history** saved in **SQLite**
- **Dashboard**: total reviews, average score, most-reviewed language, recent reviews
- **Progress bar**, loading states, error handling and **logging**
- Fully configured through a **`.env`** file

---

## 🗂️ Folder structure

```
AI-Code-Reviewer/
├── app.py                     # Streamlit frontend entry point
├── config.py                  # Typed settings loaded from .env
├── run.sh                     # Starts backend + frontend together
├── requirements.txt
├── .env.example
├── .gitignore
├── backend/
│   └── main.py                # FastAPI REST API
├── frontend/
│   └── api_client.py          # HTTP client used by the Streamlit app
├── models/
│   └── schemas.py             # Pydantic data models (the shared contract)
├── services/
│   ├── llm_service.py         # OpenAI-compatible LLM client
│   ├── orchestrator.py        # Merges AI + static analysis
│   └── exporter.py            # Markdown & PDF export
├── reviewers/
│   ├── base_reviewer.py       # Abstract base for static tools
│   ├── python_reviewer.py     # pylint / flake8 / radon / bandit
│   ├── native_reviewers.py    # ESLint / cppcheck
│   └── runner.py              # Picks reviewers by language
├── database/
│   └── db.py                  # SQLite history & dashboard stats
├── utils/
│   ├── logger.py              # Shared logging setup
│   └── language_detector.py   # Filename + content language detection
├── static/
│   └── sample_buggy.py        # Demo file with deliberate issues
├── reports/                   # Generated PDFs / Markdown (gitignored)
├── logs/                      # Log files (gitignored)
└── tests/
    └── test_core.py           # pytest unit tests
```

---

## ⚙️ Installation

> Requires **Python 3.10+**. Works comfortably on 8 GB RAM — no GPU needed.

```bash
# 1. Clone and enter the project
git clone <your-repo-url> AI-Code-Reviewer
cd AI-Code-Reviewer

# 2. Create a virtual environment (recommended)
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure your API key
cp .env.example .env
# then open .env and set LLM_PROVIDER, LLM_MODEL and LLM_API_KEY
```

### Choosing an LLM provider

The app uses one OpenAI-compatible client for all providers — just set the
right values in `.env`:

| Provider   | `LLM_PROVIDER` | Example `LLM_MODEL`   | Where to get a key            |
|------------|----------------|------------------------|-------------------------------|
| Google Gemini | `gemini`    | `gemini-2.0-flash`     | aistudio.google.com           |
| OpenAI     | `openai`       | `gpt-4o-mini`          | platform.openai.com           |
| OpenRouter | `openrouter`   | `openai/gpt-4o-mini`   | openrouter.ai                 |

The base URL is filled in automatically per provider, but you can override it
with `LLM_BASE_URL` if needed.

### Optional external tools

These add extra static analysis but are **not required** — the app skips them
if they are missing:

```bash
npm install -g eslint          # JavaScript linting
sudo apt-get install cppcheck  # C / C++ analysis (Debian/Ubuntu)
```

---

## ▶️ How to run

The app has two parts: the **FastAPI backend** and the **Streamlit frontend**.

**Option A — one command (Linux/macOS):**

```bash
bash run.sh
```

**Option B — two terminals (any OS):**

```bash
# Terminal 1 — backend
uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload

# Terminal 2 — frontend
streamlit run app.py
```

Then open the Streamlit URL shown in the terminal (usually
`http://localhost:8501`). Try the included `static/sample_buggy.py` to see the
reviewer in action.

### Running the tests

```bash
pytest -v
```

---

## 📸 Screenshots

*(Add your own screenshots here once running.)*

| Review page | Dashboard |
|-------------|-----------|
| ![Review](docs/screenshot_review.png) | ![Dashboard](docs/screenshot_dashboard.png) |

---

## 🧠 How it works

1. The frontend sends your code to the FastAPI `/review` endpoint.
2. The **orchestrator** detects the language and asks the **LLM** for a
   structured JSON review (scores, issues, fixed code).
3. In parallel it runs the relevant **static-analysis tools** and converts
   their output into the same issue format.
4. Results are **merged**, and the static findings adjust the final scores so
   the numbers reflect tool-verified problems — not just the model's opinion.
5. The review is saved to **SQLite** and returned to the UI for display and
   export.

---

## 🚀 Future improvements

- Inline line-by-line annotations on the code itself
- Batch review of an entire ZIP with a combined report
- GitHub PR integration (review on push)
- User accounts and cloud-hosted history
- Caching identical reviews to save API calls
- More languages (Go, Rust, TypeScript, PHP)

---

## 📄 License

Released under the **MIT License**. See `LICENSE` for details.
