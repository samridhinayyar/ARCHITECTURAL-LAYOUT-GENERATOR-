#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then python3 -m venv .venv; fi
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip install -r requirements-bim.txt || echo 'Optional IFC dependency unavailable.'
python setup_mysql.py
if [ ! -f knowledge-local/index.sqlite3 ]; then python knowledge_index.py knowledge_base/example_references.json; fi
export ARCH_AI_PROVIDER=ollama
export OLLAMA_MODEL="${OLLAMA_MODEL:-qwen2.5:7b}"
export ARCH_AI_ACCOUNT_ACCESS=1
printf '\nOpen the configured PUBLIC_ORIGIN (default http://127.0.0.1:8000). Register separate accounts.\n'
exec python archlayout.py
