#!/usr/bin/env bash
# Runs the test-suite from the WSL venv created by wsl_setup.sh. Usage: scripts/wsl_test.sh [pytest args]
set -euo pipefail
cd "$(dirname "$0")/.."
"$HOME/ripree-venv/bin/python" -m pytest -p no:cacheprovider "$@"
