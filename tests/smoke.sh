#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "=== Python syntax ==="
python3 -m py_compile "$ROOT/bin/codex-profile-manager.py"
python3 -m py_compile "$ROOT/bin/send_buttons.py"
python3 -m py_compile "$ROOT/bin/gptprof_autoswitch.py"
python3 -m py_compile "$ROOT/bin/quota_card.py"
python3 -m py_compile "$ROOT/bin/glmprof.py"
python3 -m py_compile "$ROOT/bin/claudeprof.py"
python3 -m py_compile "$ROOT/bin/gemprof.py"
python3 -m py_compile "$ROOT/bin/register_prof_commands.py"
python3 -m unittest discover -s "$ROOT/tests" -p 'test_register_prof_commands.py' -v

ROOT="$ROOT" python3 - <<'PY'
import importlib.util
import os
from pathlib import Path

path = Path(os.environ["ROOT"]) / "bin" / "gptprof_autoswitch.py"
spec = importlib.util.spec_from_file_location("gptprof_autoswitch", path)
module = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(module)

cases = [
    ({"secondary_left": 23}, False),
    ({"secondary_left": 23, "usage_error": "usage TimeoutError"}, False),
    ({"secondary_left": 23, "usage_error": "usage 429"}, False),
    ({"secondary_left": 23, "usage_error": "token_invalidated"}, True),
    ({"secondary_left": 5}, True),
    ({"primary_left": 4, "secondary_left": 23}, True),
]
for usage, expected in cases:
    assert module.should_switch(usage) is expected, (usage, expected)
assert module.score({"primary_left": None, "secondary_left": 23}) == 23
print("autoswitch decision tests: ok")
PY

echo "=== JS syntax ==="
if command -v node >/dev/null 2>&1; then
  node --check "$ROOT/plugin/index.js"
fi

# Only flag real-looking tokens (sk-, gho_, real JWT eyJ...)
# Allow placeholder syntax: <TOKEN>, ey..., null, "", etc.
if grep -RInE '(sk-[A-Za-z0-9]{20,}|gho_[A-Za-z0-9]{30,}|"refresh_token"\s*:\s*"[^"<]{20,}"|"access_token"\s*:\s*"eyJ[a-zA-Z0-9_-]{40,}")' "$ROOT" \
  --exclude-dir=.git --exclude=smoke.sh --exclude=*.pyc; then
  echo "Potential secret found" >&2
  exit 1
fi

# Public hygiene: block private/user-specific literals while allowing generic env var names.
if grep -RInE '(Human20|human20|ChipCR|chipmanager|617744661|/home/chip|/opt/telegram-chip|138\.201\.30\.209|157\.180\.97\.244|72\.56\.32\.125|185\.212\.129\.177|gptinvest23|markov495|mynightfly|omnifocusme|mintsage|skills/chip/hcp|CHIP_DM)' "$ROOT" \
  --exclude-dir=.git --exclude=smoke.sh --exclude=*.pyc; then
  echo "Private/operator-specific literal found" >&2
  exit 1
fi

echo "smoke: ok"
