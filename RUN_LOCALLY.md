# Run AI CV Advisory Board locally

Everything runs on your computer. Google sign-in, Firestore, Cloud Storage, OpenAI, and job-page downloads are all **mocked**, so you need no Google account, no API key, and no internet connection after installing.

You are signed in automatically as the test account **`example@test.com`** (also the admin).

---

## 1. One-time setup

You need **Python 3.11+** (3.12 recommended) and **Git**.

```powershell
# Windows PowerShell
cd C:\Users\PC\Projects
git clone https://github.com/carlosan1708/ai-cv-advisory-board-production.git
cd ai-cv-advisory-board-production
```

The run script below creates `.venv` and installs dependencies on its first run. To do it by hand instead:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\python -m playwright install chromium   # only needed for browser (E2E) tests
```

## 2. Start the app

```powershell
.\scripts\run-local.ps1
```

If PowerShell says scripts are disabled, use:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\run-local.ps1
```

On macOS, Linux, or Git Bash: `./scripts/run-local.sh`

Then open **http://127.0.0.1:8000/dashboard**. Stop the app with `Ctrl+C`.

You start with a sample CV ("Alex Morgan") and three applications: Northwind AI (applied, has a posting file), Contoso (interested, has a job link), and Fabrikam (interviewing). Data is kept in memory: restarting the app resets it to this sample.

| Option (PowerShell) | Option (bash) | What it does |
| --- | --- | --- |
| `-Port 8010` | `PORT=8010` | Use another port |
| `-Empty` | `EMPTY=1` | Start with an empty workspace |
| `-Rules` | `RULES=1` | Rule-based AI instead of the OpenAI mock |

The server reloads automatically when you save a Python file. For HTML, CSS, or JS changes just refresh the browser.

## 3. Things to try

- **Dashboard** → click the **Contoso** card → **Get board review** → **Run board review**. The job link is turned into a posting by the mock (no download) and the report is labelled `mock:gpt-6.1-terra`.
- **Guided review** → *A new posting* → paste any link such as `https://boards.greenhouse.io/acme/jobs/senior-data-engineer`. Company and role fill in from the link.
- Paste a link whose host contains `blocked` (e.g. `https://blocked.example/jobs/x`) to see the "site can't be read" error.
- **Improve CV**, **Answers**, **Practice** tabs on any application, **CV Library**, and **Access** (admin) all work offline.

## 4. Run the checks

```powershell
.venv\Scripts\python -m ruff check .
.venv\Scripts\python -m mypy
.venv\Scripts\python -m pytest
```

In Windows Command Prompt, the worktree's `pytest.cmd` runs the same suite with the local
virtual environment. For a runner that disables current-directory command discovery,
use `.\pytest.cmd` or put `.venv\Scripts` on that step's `PATH` before running `pytest`.

Browser (E2E) tests need the app running. In one terminal start it with `.\scripts\run-local.ps1 -Empty`, then in a second terminal:

```powershell
.venv\Scripts\python -m pytest tests_e2e --override-ini=testpaths=tests_e2e --no-cov -q
```

## 5. In VS Code

Open the folder (`code .`). The project includes:

- **Terminal → Run Task…** → `Run app locally (mocked)`, `Run unit tests`, `Run E2E tests`, `Lint and type-check`.
- **Run and Debug** (`F5`) → `App (local, mocked)` starts the server under the debugger, so breakpoints in `src/advisory` work.

When VS Code asks for a Python interpreter, choose `.venv\Scripts\python.exe`.

## What is mocked

| In production | Locally | Setting |
| --- | --- | --- |
| Google sign-in | Always `example@test.com` | `ADVISORY_AUTH_MODE=development` |
| Firestore + Cloud Storage | In-memory (reset on restart) | `ADVISORY_REPOSITORY_BACKEND=memory` |
| OpenAI API | Offline mock: real prompts and JSON validation, rule-based answers | `ADVISORY_AI_PROVIDER=mock` |
| Downloading job pages | Posting built from the link | `ADVISORY_JOB_FETCHER=mock` |
| Secret Manager | Not used | — |

All settings are listed in [`.env.example`](.env.example). The mocks are in [`src/advisory/mocks.py`](src/advisory/mocks.py). Production refuses to start with any mock or with demo data.

## Troubleshooting

- **Port 8000 already in use**: run with `-Port 8010`, or stop the other process:
  `Get-NetTCPConnection -LocalPort 8000 -State Listen | % { Stop-Process -Id $_.OwningProcess }`
- **`py` not found**: install Python from python.org (tick "Add to PATH"), or use `python -m venv .venv`.
- **Dependencies changed** (after `git pull`): `.venv\Scripts\python -m pip install -e ".[dev]"`
