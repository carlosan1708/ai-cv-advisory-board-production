#!/usr/bin/env sh
# Run the app on this computer with every external service mocked (macOS / Linux / Git Bash).
#   ./scripts/run-local.sh            -> http://127.0.0.1:8000, signed in as example@test.com
#   PORT=8010 ./scripts/run-local.sh  -> another port
#   EMPTY=1 ./scripts/run-local.sh    -> start without the sample CV and applications
#   RULES=1 ./scripts/run-local.sh    -> rule-based AI instead of the OpenAI mock
set -e
cd "$(dirname "$0")/.."
PORT="${PORT:-8000}"

if [ -x .venv/bin/python ]; then PY=.venv/bin/python
elif [ -x .venv/Scripts/python.exe ]; then PY=.venv/Scripts/python.exe
else
  echo "Creating .venv ..."
  python3 -m venv .venv 2>/dev/null || python -m venv .venv
  if [ -x .venv/bin/python ]; then PY=.venv/bin/python; else PY=.venv/Scripts/python.exe; fi
fi
if ! "$PY" -c "import advisory, uvicorn" 2>/dev/null; then
  echo "Installing dependencies ..."
  "$PY" -m pip install --quiet --upgrade pip
  "$PY" -m pip install --quiet -e ".[dev]"
fi

export ADVISORY_ENVIRONMENT=local
export ADVISORY_AUTH_MODE=development
export ADVISORY_TEST_ACCOUNT_EMAIL=example@test.com
export ADVISORY_ADMIN_EMAILS=example@test.com
export ADVISORY_REPOSITORY_BACKEND=memory
if [ -n "$RULES" ]; then export ADVISORY_AI_PROVIDER=rules; else export ADVISORY_AI_PROVIDER=mock; fi
export ADVISORY_JOB_FETCHER=mock
if [ -n "$EMPTY" ]; then export ADVISORY_SEED_DEMO_DATA=false; else export ADVISORY_SEED_DEMO_DATA=true; fi
unset OPENAI_API_KEY ADVISORY_OPENAI_API_KEY

echo ""
echo "AI CV Advisory Board (local, all services mocked)"
echo "  Open      http://127.0.0.1:$PORT/dashboard"
echo "  Account   example@test.com (admin)"
echo "  AI        $ADVISORY_AI_PROVIDER   Job links: mock   Data: in memory (reset on restart)"
echo ""
exec "$PY" -m uvicorn advisory.web:app --reload --app-dir src --host 127.0.0.1 --port "$PORT"
