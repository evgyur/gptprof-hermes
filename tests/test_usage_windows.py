from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SEND_BUTTONS = ROOT / "bin" / "send_buttons.py"
AUTOSWITCH = ROOT / "bin" / "gptprof_autoswitch.py"


def load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def profiles():
    return {
        "alpha": {
            "email": "alpha@example.test",
            "plan": "pro",
            "access_token": "token-alpha",
            "refresh_token": "refresh-alpha",
        },
        "beta": {
            "email": "beta@example.test",
            "plan": "pro",
            "access_token": "token-beta",
            "refresh_token": "refresh-beta",
        },
    }


def test_sync_all_profiles_can_target_isolated_auth_store(tmp_path):
    module = load_module(SEND_BUTTONS, "gptprof_send_buttons_test")
    auth_path = tmp_path / "profile" / "auth.json"
    auth_path.parent.mkdir()
    auth_path.write_text(
        json.dumps({"credential_pool": {"other-provider": [{"id": "keep"}]}}),
        encoding="utf-8",
    )

    selected = module.sync_all_profiles_to_auth(
        active_slug="beta",
        profiles=profiles(),
        auth_path=auth_path,
    )

    auth = json.loads(auth_path.read_text(encoding="utf-8"))
    rows = auth["credential_pool"]["openai-codex"]
    assert selected == "beta"
    assert [row["profile"] for row in rows] == ["beta", "alpha"]
    assert auth["credential_pool"]["other-provider"] == [{"id": "keep"}]


def test_profile_mirror_syncs_pool_and_native_preference(tmp_path, monkeypatch):
    module = load_module(AUTOSWITCH, "gptprof_autoswitch_mirror_test")
    root = tmp_path / ".hermes"
    home = root / "profiles" / "worker"
    home.mkdir(parents=True)
    (home / "config.yaml").write_text(
        "credential_pool_strategies:\n  openai-codex: fill_first\n",
        encoding="utf-8",
    )
    manifest = root / "gptprof-autoswitch-profiles.json"
    manifest.write_text('{"version":1,"profiles":["worker"]}\n', encoding="utf-8")
    monkeypatch.setattr(module, "AUTH_PATH", root / "auth.json")
    monkeypatch.setattr(module, "MIRROR_MANIFEST_PATH", manifest)
    monkeypatch.setattr(module.gptprof, "load_profiles", profiles)

    module.sync_profile_mirrors("beta", profiles(), reset_active_status=False)

    auth = json.loads((home / "auth.json").read_text(encoding="utf-8"))
    preference = json.loads((home / "codex-account-preference.json").read_text(encoding="utf-8"))
    selected = next(
        row for row in auth["credential_pool"]["openai-codex"]
        if row["id"] == preference["entry_id"]
    )
    assert selected["profile"] == "beta"
    assert (home / "codex-account-preference.json").stat().st_mode & 0o777 == 0o600


def test_profile_mirror_rejects_non_fill_first_strategy(tmp_path, monkeypatch):
    module = load_module(AUTOSWITCH, "gptprof_autoswitch_strategy_test")
    root = tmp_path / ".hermes"
    home = root / "profiles" / "worker"
    home.mkdir(parents=True)
    (home / "config.yaml").write_text(
        "credential_pool_strategies:\n  openai-codex: round_robin\n",
        encoding="utf-8",
    )
    manifest = root / "gptprof-autoswitch-profiles.json"
    manifest.write_text('{"version":1,"profiles":["worker"]}\n', encoding="utf-8")
    monkeypatch.setattr(module, "AUTH_PATH", root / "auth.json")
    monkeypatch.setattr(module, "MIRROR_MANIFEST_PATH", manifest)

    with pytest.raises(RuntimeError, match="must use fill_first"):
        module.mirror_profile_homes()
