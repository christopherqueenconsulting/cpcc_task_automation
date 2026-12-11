# CPCC Task Automation

> Automation for the recurring admin work of teaching programming courses at CPCC: attendance, project feedback, assignment and exam grading, and withdrawals, BrightSpace grade write-back is draft-only and the withdrawals tracker sync is dry-run by default; attendance is written directly to MyColleges.

Status (2026-12-11): active. Latest release is v1.0.0, published 2026-12-05.

## Overview

**CPCC Task Automation** is a Python application for CPCC instructors. It combines browser automation (Selenium) against BrightSpace and MyColleges, LLM calls through OpenRouter (direct OpenAI is used only for audio and video transcription), and a multi-page Streamlit interface.

**Target Users**: College instructors at Central Piedmont Community College (CPCC), particularly those teaching programming courses.

It is a personal tool, built and used against my own courses. I have not measured time savings formally, so this README does not quote any.

### Core Features

- **Attendance Tracking**: Scrapes BrightSpace assignments and quizzes (discussion scraping is present but disabled in `brightspace.py`) and records attendance in MyColleges
- **Project Feedback**: LLM-generated feedback on student submissions, exported as Word documents
- **Assignment / Exam Grading**: Grades submissions against rubrics and error definitions; a local compiler gate (`g++`/`clang++`, `javac`, Python `compile()`) checks the "Does Not Compile" determination on the rubric grading path (`rubric_grading.py` `apply_compile_gate`); the error-definitions-only and Flowgorithm paths do not run it
- **BrightSpace Fetch and Draft Write-back**: Collects submissions from a BrightSpace assignment or quiz URL, and is built to push scores and feedback back to BrightSpace as drafts only (it never clicks Publish); the live fill-and-save flow is marked unverified in `brightspace_writeback.py` and defaults to dry-run
- **Withdrawals**: Scrapes withdrawal data from MyColleges into local CSVs and syncs them to the tracker (dry-run by default); runs from the CLI `PROCESS_WITHDRAWALS` action or as the final step of the Streamlit Take Attendance page (`attendance_screenshot.py`)
- **Student Lookup**: Finds a student by email, name, or student ID across the courses listed in MyColleges

## Quick Start

### Prerequisites

- Python 3.12+
- [Poetry](https://python-poetry.org/docs/#installation) (CI pins 1.7.1)
- Chrome browser, or Docker for the Selenium Chrome container (see Docker Support)
- Git

### Installation

1. **Clone the repository:**
   ```bash
   git clone https://github.com/christopherqueenconsulting/cpcc_task_automation
   cd cpcc_task_automation
   ```

2. **Install dependencies:**
   ```bash
   poetry install
   ```
   macOS: `poetry install --with dev,test` (adds watchdog for Streamlit hot reload).

3. **Configure credentials:**
   Create `.streamlit/secrets.toml` with your credentials (see Configuration section below)

### Running the Application

#### Option 1: Interactive Launcher (Recommended)
```bash
./run.sh
```
Follow the prompts to choose between Streamlit UI or CLI mode. The launcher loads `.env` if present (values are taken literally, so a `$` in a password is kept; see `src/cqc_cpcc/utilities/dotenv_export.py`) and uses `dialog` for the menu when it is installed.

#### Option 2: Streamlit UI
```bash
poetry run streamlit run src/cqc_streamlit_app/Home.py
```
Open your browser to `http://localhost:8501`

#### Option 3: Command Line Interface
```bash
poetry run python -m cqc_cpcc.main
```
Follow the interactive prompts to select an action: `TAKE_ATTENDANCE`, `GIVE_FEEDBACK`, `GRADE_EXAM`, or `PROCESS_WITHDRAWALS`. `GRADE_EXAM` is not implemented in the CLI yet (it logs a warning); use the Streamlit "Grade Assignment" page for grading.

## Configuration

### Settings

Configure these settings in `.streamlit/secrets.toml` (for local development) or environment variables (for deployment). `.env.example` lists the main variables; see `src/cqc_cpcc/utilities/env_constants.py` for the full set. The web app requires only `OPENROUTER_API_KEY`, `INSTRUCTOR_USERID`, and `INSTRUCTOR_PASS`; `OPENAI_API_KEY` is optional and needed only for audio and video transcription (`src/cqc_streamlit_app/app_pages/settings.py`). Note that `.env.example` still lists the legacy `CQC_OPENAI_DEBUG*` names; the code reads `CQC_AI_DEBUG`, `CQC_AI_DEBUG_REDACT`, and `CQC_AI_DEBUG_SAVE_DIR`.

```toml
OPENAI_API_KEY = "sk-..."              # optional; audio/video transcription only
OPENROUTER_API_KEY = "sk-..."          # OpenRouter API key (recommended)
INSTRUCTOR_USERID = "your_username"     # MyColleges/BrightSpace username
INSTRUCTOR_PASS = "your_password"       # MyColleges/BrightSpace password
FEEDBACK_SIGNATURE = "Professor Name"   # signature for feedback documents; default "Your Instructor"
ATTENDANCE_TRACKER_URL = "https://..."  # optional; needed for the tracker sync (SharePoint/Excel Online)
WITHDRAWALS_CSV_DIR = "./output/withdrawals"  # required only for withdrawals; local CSVs (one per term); no default on purpose
```

**Note:** The Grade Assignment page calls models through OpenRouter (Auto Router off by default; default model `openai/gpt-5`) because auto-routing has picked weaker models for correctness-critical grading. The Give Feedback page and the Flowgorithm grader also send their model calls through OpenRouter; direct OpenAI is used only for audio and video transcription (see `docs/PRIVACY_AND_TELEMETRY.md`).

### Optional Settings

Values shown are the defaults in `src/cqc_cpcc/utilities/env_constants.py`.

```toml
HEADLESS_BROWSER = "true"               # Run browser in headless mode
WAIT_DEFAULT_TIMEOUT = "15"             # Selenium wait timeout (seconds)
MAX_WAIT_RETRY = "2"                    # Max retries for wait operations
RETRY_PARSER_MAX_RETRY = "5"            # Max retries for LLM output parsing
OPENROUTER_ALLOWED_MODELS = ""          # Comma-separated model patterns for the Auto Router
BROWSER_TYPE = ""                       # DOCKER_CHROME | LOCAL_CHROME | BROWSERLESS (unset = prompt)
DOCKER_TYPE = ""                        # LOCAL | REMOTE (unset = prompt)
```

## Tech Stack

### Core Technologies
- **Python**: 3.12+
- **Web Scraping**: Selenium 4.x, webdriver-manager, chromedriver-autoinstaller
- **AI/ML**: OpenAI Python SDK 2.x with structured outputs, OpenRouter, LangChain-Core (callbacks and types), LangChain-OpenAI (`ChatOpenAI` in the Streamlit app)
- **UI Framework**: Streamlit 1.x (multi-page app)
- **Testing**: pytest, pytest-mock, pytest-asyncio, Playwright (e2e)

### Key Libraries
- **Data Processing**: pandas, BeautifulSoup4, python-docx, mammoth, pypdf, pymupdf
- **Date/Time**: dateparser (stdlib `datetime`)
- **Environment**: `os.environ` via `env_constants.py`
- **Display**: pyvirtualdisplay (for headless browser automation)

## Project Structure

Abbreviated; see `docs/src-cqc-cpcc.md` and `docs/src-cqc-streamlit-app.md` for older per-module notes (they predate the compiler gate, BrightSpace fetch/write-back, rubric grading, scoring engine and OpenRouter client).

```
cpcc_task_automation/
├── src/
│   ├── cqc_cpcc/              # Core automation package
│   │   ├── main.py            # CLI entry point
│   │   ├── attendance.py      # Attendance automation
│   │   ├── brightspace.py     # BrightSpace scraping
│   │   ├── my_colleges.py     # MyColleges integration
│   │   ├── project_feedback.py # Feedback generation
│   │   ├── exam_review.py     # Exam grading logic
│   │   ├── rubric_grading.py  # Rubric-based grading
│   │   ├── withdrawal_processing.py # Withdrawals scrape/store/sync
│   │   ├── find_student.py    # Student lookup
│   │   ├── scoring/           # Deterministic rubric scoring engine
│   │   └── utilities/         # Shared utilities
│   │       ├── selenium_util.py # Selenium helpers, MFA prompt handling
│   │       ├── brightspace_fetch.py     # Submission collection
│   │       ├── brightspace_writeback.py # Draft grade write-back
│   │       ├── compiler_gate.py # Real-compiler check for "Does Not Compile"
│   │       ├── date.py        # Date/time utilities
│   │       ├── logger.py      # Logging configuration
│   │       └── AI/            # OpenAI/OpenRouter clients, prompts, telemetry
│   └── cqc_streamlit_app/     # Streamlit UI package
│       ├── Home.py            # Entry point: builds the navigation (st.navigation)
│       ├── navigation.py      # Page list: sections, titles, icons, legacy pages
│       └── app_pages/         # Grade assignment, Flowgorithm, Give feedback, Take attendance,
│                              # Find student, Settings, Exams (legacy, behind a preference)
├── tests/                     # unit/, integration/, e2e/
├── docs/                      # Documentation
├── scripts/                   # Shell and Python helper scripts
├── pyproject.toml             # Poetry configuration
└── docker-compose.yml         # Selenium Chrome container (not the app)
```

## Running Tests

```bash
# Run all tests
poetry run pytest

# Run only unit tests
poetry run pytest -m unit

# Run only integration tests
poetry run pytest -m integration

# Run with coverage report
poetry run pytest --cov=src --cov-report=html

# Show slowest tests
poetry run pytest --durations=5
```

## Available Scripts

```bash
./run.sh                                 # Interactive launcher
./scripts/run_tests.sh                   # Run test suite
./scripts/kill_selenium_drivers.sh       # Kill stuck Selenium processes
```

## How it works

The pieces, and how data moves between them:

1. **Collect.** Selenium drives Chrome through BrightSpace and MyColleges, logged in as the instructor (`brightspace.py`, `my_colleges.py`, `utilities/selenium_util.py`). Multi-factor prompts are shown in the Streamlit page for the instructor to approve. There is no use of a BrightSpace API.
2. **Fence.** Text scraped from BrightSpace, uploaded files and student programs goes into prompts between per-call random-nonce markers, which are meant to make the model treat it as data. This lowers the prompt-injection risk but is not a guarantee, which is why the instructor reviews the output (`utilities/AI/untrusted_fence.py`).
3. **Model call.** Prompts go to OpenRouter and the model provider it routes to (direct OpenAI is used only for audio and video transcription). Student submission text and code are part of those prompts; see Limits. Calls use structured outputs and retries on malformed answers (`utilities/AI/openrouter_client.py`, `openai_client.py`).
4. **Check.** On the rubric grading path, a local compiler (`g++`/`clang++`, `javac`, Python `compile()`) decides "Does Not Compile", and a deterministic engine turns rubric results into scores (`utilities/compiler_gate.py`, `scoring/rubric_scoring_engine.py`).
5. **Output.** Feedback is exported as Word documents. Attendance is written to MyColleges. BrightSpace grades are written back as drafts by default, and the write defaults to dry-run. An opt-in checkbox on the assignment route saves with Update for learners whose grade is already published, which republishes that change at once (`utilities/brightspace_writeback.py`).

The Streamlit app (`src/cqc_streamlit_app`) and the CLI (`src/cqc_cpcc/main.py`) are two front ends over the same `cqc_cpcc` package. The per-feature steps are under Features in Detail below.

## Features in Detail

### 1. Take Attendance

Calculates student attendance by analyzing activity completion in BrightSpace and records results in MyColleges.

**How it works:**
1. Logs into MyColleges to retrieve course list
2. For each course, scrapes BrightSpace assignments and quizzes
3. Identifies students who completed activities in the configured date range
4. Records attendance in MyColleges
5. Optionally processes withdrawals and syncs them to the tracker workbook (dry-run by default)

Attendance collects through today, leaves today open for the next run, and supports
historical EVA re-runs, assignment changes, and resets. See
[Attendance and EVA recovery](docs/attendance-eva-recovery.md) for the recovery workflow.

### 2. Give Feedback

Generates feedback on student programming projects with an LLM.

**How it works:**
1. Reads student submission files (the CLI path pulls them from BrightSpace)
2. Parses content (code, documents)
3. Sends to the model with project instructions and rubric
4. Generates structured feedback with specific issues and suggestions
5. Creates Word documents with feedback

### 3. Grade Assignment / Exam

Grades programming submissions against rubrics and error definitions.

**How it works:**
1. Analyzes assignment instructions and (optionally) solution code
2. Loads or generates error definitions (major/minor) for the assignment
3. Evaluates each student submission against the rubric
4. On the rubric path, runs the compiler gate so "Does Not Compile" is decided by a real compiler
5. Calculates scores with the deterministic scoring engine and generates feedback
6. Optionally writes score and feedback back to BrightSpace as a draft

## Documentation

For detailed technical documentation, see:

- **[docs/README.md](docs/README.md)** - Documentation hub and index
- **[ARCHITECTURE.md](docs/ARCHITECTURE.md)** - System architecture and design decisions
- **[PRODUCT.md](docs/PRODUCT.md)** - Product features and user personas
- **[CONTRIBUTING.md](docs/CONTRIBUTING.md)** - Development guidelines
- **[RELEASING.md](docs/RELEASING.md)** - Versioning, prereleases, release and rollback; see also [CHANGELOG.md](CHANGELOG.md)

## Important Notes

### BrightSpace Integration
- Uses Selenium web scraping (not BrightSpace API)
- Attendance is inferred from activity completion dates
- Date range: ledger-driven recovery through today; today stays open and is revisited on the next run
- Scraping is slow; it walks the BrightSpace pages for each course

### MyColleges Integration
- Requires instructor login credentials
- Handles Duo and Microsoft Authenticator MFA prompts by surfacing them in the UI for the instructor to approve
- Records official attendance per course section

### AI Features
- The direct OpenAI client is used only for audio and video transcription; student grading and feedback prompts go through OpenRouter. The Streamlit Grade Assignment page defaults to `openai/gpt-5` via OpenRouter
- API usage is metered (pay per token); I have not tracked per-student cost
- Retry logic for malformed responses: 3 total attempts in the OpenRouter client, which retries the same structured request (`DEFAULT_MAX_RETRIES` in `openrouter_client.py`); the OpenAI client also has up to 3 retries, with a plain-JSON fallback prompt (`openai_client.py`)

### Security
- Credentials are read from environment variables or `.streamlit/secrets.toml`, not from code
- The AI debug log (when on) masks fields named like keys, tokens, secrets, passwords or api, plus email, SSN-shaped and phone-shaped strings (`CQC_AI_DEBUG_REDACT=true` by default), and files on disk always get student identifiers scrubbed. Both are pattern scans, not guarantees, so treat saved debug files as student records
- Withdrawals write student data to local CSVs under `WITHDRAWALS_CSV_DIR`; that directory has no default so it is never written somewhere unexpected
- A `PII Guard` CI workflow (`scripts/pii_guard.py`) fails the build on BrightSpace folder-name and id patterns, cpcc.edu addresses and tokens already on a hashed denylist. It is a pattern scan and does not catch an arbitrary student name
- The Take Attendance live browser view (Docker browser, `HEADLESS_BROWSER=false`) shows MyColleges and BrightSpace pages with student names, which are FERPA education records. Its URL carries the noVNC password and `view_only=true` is only a client setting, so never share the page or the URL. noVNC is bound to `127.0.0.1` by default; before binding it elsewhere or setting `VNC_PUBLIC_URL`, change `SELENIUM_VNC_PASSWORD` from the public default `secret`, require authentication at your proxy (limited to the instructor) and use https (see `.env.example`)
- Runtime log redaction, retention limits and the optional PostHog analytics are described in [docs/PRIVACY_AND_TELEMETRY.md](docs/PRIVACY_AND_TELEMETRY.md) (`poetry install -E telemetry` to enable analytics)

## Testing

### Running Tests Locally

The project uses pytest for testing. You can run tests using the provided script:

```bash
# Interactive mode - select test type from menu
./scripts/run_tests.sh

# Non-interactive mode - specify test type
./scripts/run_tests.sh unit       # Run unit tests only
./scripts/run_tests.sh all        # Run all tests
./scripts/run_tests.sh integration # Run integration tests
./scripts/run_tests.sh e2e        # Run end-to-end tests
```

Or use Poetry directly:

```bash
# Run unit tests with coverage
poetry run pytest -m unit --ignore=tests/e2e --cov=src

# Run all tests
poetry run pytest
```

### Continuous Integration (CI)

The project uses GitHub Actions for automated testing:

- **unit-tests.yml**: Runs unit shards, exhaustive compiler checks, integration tests, and Playwright E2E tests in parallel on pull requests, merge queues, and pushes to `master`; uploads each coverage report and sends one Codecov completion signal after all test lanes pass

To enable required status checks for pull requests, see **[docs/ci-branch-protection.md](docs/ci-branch-protection.md)** for detailed setup instructions.

## GitHub Actions

Workflows in `.github/workflows/`:
- **unit-tests.yml**: Unit shards, exhaustive compiler checks, integration/E2E tests, and Codecov finalization (PRs, merge queue, and pushes to `master`)
- **codeql.yml**, **pii-guard.yml**: Code scanning and student-PII guard (secret scanning is the GitGuardian GitHub app, not a workflow)
- **dependabot-auto-merge.yml**, **dependabot-ci-autofix.yml**: Dependabot housekeeping
- **release.yml**: A pushed tag `vX.Y.Z` or `vX.Y.Z-rcN` creates a GitHub release (see `docs/RELEASING.md`)

## Docker Support

```bash
docker compose up -d selenium-chrome
```

This starts only a `selenium/standalone-chrome` container (host ports 14444 and 17900 by default; the noVNC port 17900 is published on `127.0.0.1` only, change it with `SELENIUM_VNC_BIND`) for the `DOCKER_CHROME` browser type. With `HEADLESS_BROWSER=false`, the Take Attendance page opens on Tab snapshots, offers a live picture of that browser under Live browser (the instructor opens it when wanted) and offers Pause and Resume; see `.env.example` for `SELENIUM_VNC_BIND`, `SELENIUM_VNC_PASSWORD` and `VNC_PUBLIC_URL`. A paused run holds the grid's only browser slot and resumes by itself after 30 minutes. If a run is left stuck or its page is gone, restart the Streamlit process (`poetry run streamlit run src/cqc_streamlit_app/Home.py`; this ends the run) and free the browser slot with `docker compose -p cpcc_task_automation restart selenium-chrome` (otherwise the grid frees it after `SE_NODE_SESSION_TIMEOUT`, 600 s). There is no Dockerfile for the app itself. Port and project-name overrides come from `.env` if present.

## Limits

- It is a personal tool, built and used against one instructor's own courses. It has no multi-user mode, and each instructor needs their own setup.
- It reads BrightSpace and MyColleges by browser scraping, not through an API. A change to either site's pages can break a collector until the locators are updated.
- Live BrightSpace and MyColleges actions run under the instructor's own login, with the instructor present to approve multi-factor prompts and to review the results.
- Attendance is written to MyColleges directly. BrightSpace grade write-back is draft-only, defaults to dry-run, and its live fill-and-save flow is marked unverified in `brightspace_writeback.py`. The app never clicks Publish or Retract. The one exception is the opt-in checkbox above (off by default), which saves with Update and so republishes a grade that was already published.
- Withdrawals sync to the tracker is dry-run by default.
- Model output is a draft for the instructor to read, not a final grade. The compiler gate covers only the rubric grading path.
- `GRADE_EXAM` is not implemented in the CLI; use the Streamlit Grade Assignment page.
- Discussion scraping is present but disabled.
- Student data is covered by FERPA. Student submission text and code are sent to OpenRouter and the model provider it routes to, and the app asks each request for zero data retention; the instructor is responsible for confirming the FERPA basis and vendor terms. OneCompiler and OnlineGDB, used only on an instructor click (OneCompiler receives a student's code when the instructor clicks Run in OneCompiler for that student, and the instructor's solution from the Solution tab; OnlineGDB receives code only if the instructor pastes it), have no data-processing agreement and no verified FERPA status. The repository is intended to hold no student data; the PII Guard workflow is a pattern scan, not a guarantee. Where data goes, how long it is kept and how to configure logs are in `docs/PRIVACY_AND_TELEMETRY.md`.
- Attendance is written to MyColleges live, with no dry-run and no undo in the app; recovery and re-run steps are in `docs/attendance-eva-recovery.md`.
- To roll the code back, follow the Roll back section of `docs/RELEASING.md`. Saved grading results on the instructor's machine are reused after a code rollback until regraded.
- Time savings have not been measured, so none are claimed.

## Support

- **Issues**: [GitHub Issues](https://github.com/christopherqueenconsulting/cpcc_task_automation/issues)
- **Email**: christopher.queen@gmail.com

## License

Released under [CC0 1.0 Universal](LICENSE). Most source files carry a Christopher Queen Consulting LLC header.

## Acknowledgments

Built with:
- [Streamlit](https://streamlit.io/) - Web UI framework
- [OpenAI](https://openai.com/) and [OpenRouter](https://openrouter.ai/) - Model access
- [Selenium](https://www.selenium.dev/) - Web automation
- [LangChain Core](https://www.langchain.com/) - Type definitions and callbacks

Built and maintained by [Christopher Queen Consulting](https://christopherqueenconsulting.com/?utm_source=github&utm_medium=repo&utm_campaign=cpcc_task_automation).
