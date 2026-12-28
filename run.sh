#!/usr/bin/env bash
# Sobe a aplicação inteira em http://127.0.0.1:8000 (compila o frontend só se ele mudou).
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -d backend/.venv ]; then
  python3 -m venv backend/.venv
  backend/.venv/bin/python -m pip install -r backend/requirements.txt
  backend/.venv/bin/python -m pip install -r backend/requirements-speed.txt || echo "cryptg não instalou (opcional)."
fi

index=frontend/dist/frontend/browser/index.html
if [ ! -f "$index" ] || [ -n "$(find frontend/src frontend/public frontend/package-lock.json frontend/angular.json -type f -newer "$index" -print -quit)" ]; then
  # O Angular exige Node 22+; usa a versão do frontend/.nvmrc sem mudar o padrão do nvm.
  nvm_sh="${NVM_DIR:-$HOME/.nvm}/nvm.sh"
  if [ -s "$nvm_sh" ]; then
    set +eu; . "$nvm_sh" --no-use; nvm use "$(cat frontend/.nvmrc)" >/dev/null || nvm install "$(cat frontend/.nvmrc)"; set -eu
  fi
  (cd frontend && { [ -d node_modules ] || npm ci; } && npm run build)
fi

cd backend
exec .venv/bin/python -m app.serve "$@"
