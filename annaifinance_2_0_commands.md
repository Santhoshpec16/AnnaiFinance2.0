# AnnaiFinance 2.0 — Frequently Used Commands

## Project Locations

| Area | Path |
| :--- | :--- |
| **Project root** | `~/projects/AnnaiFinance` |
| **Backend** | `~/projects/AnnaiFinance/backend` |
| **Frontend** | `~/projects/AnnaiFinance/frontend` |

---

## 1. Backend

Go to backend:
```bash
cd ~/projects/AnnaiFinance/backend
```

Activate virtual environment:
```bash
source .venv/bin/activate
```

Deactivate virtual environment:
```bash
deactivate
```

Start FastAPI development server:
```bash
uvicorn app.main:app --reload
```

Stop a running server:
- Press `Ctrl+C`

Compile-check backend application files:
```bash
python -m compileall -q app
```

---

## 2. Frontend

Go to frontend:
```bash
cd ~/projects/AnnaiFinance/frontend
```

Start Vite development server:
```bash
npm run dev
```

Build frontend:
```bash
npm run build
```

Run lint checks:
```bash
npm run lint
```

---

## 3. Backend Tests

Go to backend:
```bash
cd ~/projects/AnnaiFinance/backend
```

Run the complete manual test suite:
```bash
PYTHONPATH=. python -u tests/manual_service_tests.py
```

Run the complete suite, save all terminal output (including errors) to a timestamped log file, and capture the Python test process exit code:
```bash
PYTHONPATH=. python -u tests/manual_service_tests.py 2>&1 | tee "tests/test-logs/full-test-$(date +%Y%m%d-%H%M%S).log"
test_status=${PIPESTATUS[0]}
echo "Test exit code: $test_status"
```

> **Important:** Run the test command and the two exit-code lines in the same terminal session.
> - Exit code `0` means the test process completed successfully.
> - A non-zero exit code means the test process failed.

List test logs (newest first):
```bash
ls -lt tests/test-logs/
```

View the last 100 lines of a log:
```bash
tail -n 100 tests/test-logs/<log-filename>.log
```

Search logs for failures/errors:
```bash
grep -nE 'FAIL|ERROR|Traceback|AssertionError' tests/test-logs/*.log
```

---

## 4. Database / Alembic

Go to backend and activate the virtual environment:
```bash
cd ~/projects/AnnaiFinance/backend
source .venv/bin/activate
```

Check current migration:
```bash
alembic current
```

Show migration history:
```bash
alembic history
```

---

## 5. Git — Common Checks

Go to project root:
```bash
cd ~/projects/AnnaiFinance
```

Check changed files:
```bash
git status
```

View the latest five commits:
```bash
git log -5 --oneline
```

Review unstaged changes:
```bash
git diff
```

Review staged changes:
```bash
git diff --cached
```

---

## Reminders

- Activate the backend virtual environment before running backend Python or Alembic commands.
- Run backend commands from the `backend` directory.
- Run frontend `npm` commands from the `frontend` directory.
- Test logs are stored in `backend/tests/test-logs/`.
- Review changes before committing or pushing.