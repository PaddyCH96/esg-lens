#!/usr/bin/env bash
# Run from the checkout in environment setup before saving its prepared snapshot.
set -euo pipefail
cd "$(dirname "$0")/.."
cache_root="$HOME/.cache"
if [[ "$PWD" == /workspace || "$PWD" == /workspace/* ]]; then
  cache_root=/workspace/.cache
fi
export HF_HOME="${HF_HOME:-$cache_root/huggingface}"
export PIP_CACHE_DIR="${PIP_CACHE_DIR:-$cache_root/pip}"
mkdir -p "$HF_HOME" "$PIP_CACHE_DIR"
if [[ ! -x .venv/bin/python ]]; then
  python3.12 -m venv .venv
fi
# macOS gets its native torch wheel from PyPI via the nlp extra.
if [[ "$(uname -s)" == Linux ]]; then
  .venv/bin/python -m pip install --index-url https://download.pytorch.org/whl/cpu torch==2.6.0
fi
.venv/bin/python -m pip install -e '.[nlp,dev]'
.venv/bin/python -m pip install 'https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.7.1/en_core_web_sm-3.7.1-py3-none-any.whl'
.venv/bin/python -m pip check
.venv/bin/python scripts/prepare_models.py
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 .venv/bin/python scripts/prepare_models.py
USER_AGENT='ESG Lens offline tests (ci@esg-lens.test)' .venv/bin/python -m pytest -q
