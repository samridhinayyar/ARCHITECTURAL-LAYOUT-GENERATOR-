#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then python3 -m venv .venv; fi
source .venv/bin/activate
python -m pip install -r requirements.txt
# IFC is optional; don't prevent the core demo from running if wheels are unavailable.
python -m pip install -r requirements-bim.txt || echo 'Optional IFC dependency unavailable; other features remain available.'
if [ ! -f knowledge-local/index.sqlite3 ]; then python knowledge_index.py knowledge_base/example_references.json; fi
export ARCH_AI_PROVIDER=ollama
export OLLAMA_MODEL="${OLLAMA_MODEL:-qwen2.5:7b}"
if ! curl --fail --silent --max-time 5 http://127.0.0.1:11434/api/tags >/dev/null; then
  echo 'Ollama is not reachable. Launch Ollama; Python calculations still work.'
fi
printf '\nOpen http://127.0.0.1:8000 in your browser. Ctrl+C stops the server.\n'
exec python run_demo.py
