#!/usr/bin/env bash
# Quality gate: bug-finding lint, shell syntax and tests. No headset, network or desktop needed beyond fetching tools.
set -euo pipefail
cd "$(dirname "$0")/.."
# --isolated: same result everywhere, whatever ruff config the user has.
uvx ruff@0.17.8 check --isolated --no-cache --select E9,F,B --ignore B904,B905,B007 .
bash -n install.sh
bash -n tests/run_gui_fake.sh
uv run --isolated --no-project --with pytest --with hypothesis python -m pytest -q tests  # skips the GTK tests
if python3 -c 'import gi, pytest' 2>/dev/null; then
  python3 -m pytest -q tests/test_gui_fw.py tests/test_daemon_fw.py  # GTK tests, with the system's PyGObject
fi
echo "check.sh: ok"
