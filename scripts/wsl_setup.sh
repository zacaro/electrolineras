#!/usr/bin/env bash
# Creates a Linux venv with the Home Assistant test harness (HA cannot run its tests natively on Windows).
set -euo pipefail
export PATH="$HOME/.local/bin:$PATH"
command -v uv >/dev/null || pip3 install --break-system-packages -q uv
uv venv --python 3.14 "$HOME/ripree-venv"
uv pip install --python "$HOME/ripree-venv/bin/python" pytest-homeassistant-custom-component ruff
"$HOME/ripree-venv/bin/python" -c 'import homeassistant.const as c; print(c.__version__)'
