#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
command -v python3 >/dev/null || { echo 'Install Python 3.11 or newer.'; exit 1; }
python3 -c 'import sys; assert sys.version_info >= (3,11), "Python 3.11 or newer required"'
if [ ! -x .venv/bin/python ]; then python3 -m venv .venv; fi
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python setup_mysql.py
printf '\nOpen http://127.0.0.1:8000 and create your private account.\n'
exec .venv/bin/python archlayout.py
