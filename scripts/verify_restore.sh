#!/usr/bin/env bash
# Run before any installation or download on a restored machine.
set -euo pipefail
cd "$(dirname "$0")/.."
cache_root="$HOME/.cache"
if [[ "$PWD" == /workspace || "$PWD" == /workspace/* ]]; then
  cache_root=/workspace/.cache
fi
export HF_HOME="${HF_HOME:-$cache_root/huggingface}"
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PIP_NO_INDEX=1
export USER_AGENT='ESG Lens offline tests (ci@esg-lens.test)'
python=.venv/bin/python
"$python" -m pip check
"$python" - <<'PY'
import platform
from importlib.metadata import version
from esg_lens.config import get_scoring_config

print("Python", platform.python_version(), platform.system(), platform.machine())
print("Scoring configuration", get_scoring_config().config_hash)
for package, expected in {"torch": "2.6.0", "transformers": "4.57.6", "pydantic": "2.9.0"}.items():
    installed = version(package)
    print(package, installed)
    if installed.split("+")[0] != expected:
        raise SystemExit(f"Expected {package} {expected}")
PY
"$python" -m scripts.prepare_models
"$python" -m pytest -q
"$python" - <<'PY'
import os
import tempfile
import time

from fastapi.testclient import TestClient

with tempfile.TemporaryDirectory() as folder:
    os.environ["DB_PATH"] = os.path.join(folder, "restore.db")
    os.environ["CACHE_DIR"] = os.path.join(folder, "cache")
    from esg_lens.api.main import app

    with TestClient(app) as client:
        deadline = time.monotonic() + 90
        while True:
            response = client.get("/api/v1/healthz")
            if response.status_code != 503 or time.monotonic() >= deadline:
                break
            time.sleep(1)
        response.raise_for_status()
        health = response.json()
        print(health)
        if health.get("models_loaded") is not True or health.get("db") != "ok":
            raise SystemExit("Restored API is not ready")
PY
