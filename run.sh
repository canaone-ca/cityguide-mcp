#!/bin/sh
# One command: create a virtual environment on first run, install the requirements and start the server
# with the bundled example (or pass --config my-city/config.toml).
set -e
cd "$(dirname "$0")"
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else "Python 3.11 or newer is required")'
[ -x .venv/bin/python ] || python3 -m venv .venv
.venv/bin/python -m pip install --quiet --disable-pip-version-check -r requirements.txt
exec .venv/bin/python -m cityguide_mcp.server "$@"
