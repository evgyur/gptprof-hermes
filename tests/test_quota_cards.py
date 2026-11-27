from __future__ import annotations

import importlib.util
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bin"))

from quota_card import MSK, bar, block, headline, remaining_from_used, reset_line  # noqa: E402


def load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "bin" / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


NOW = datetime(2026, 11, 27, 2, 0, tzinfo=MSK)
LATER = NOW + timedelta(hours=30)


def test_bar_floors_whole_cells():
    assert bar(100) == "🟩" * 10
    assert bar(99) == "🟩" * 9 + "⬜"
    assert bar(9.9) == "⬜" * 10
    assert bar(0) == "⬜" * 10


def test_remaining_rejects_invalid_used():
    assert remaining_from_used(13) == 87
    for bad in (True, None, "50", -1, 101, float("nan"), float("inf")):
        assert remaining_from_used(bad) is None


def test_reset_line_with_and_without_countdown():
    assert reset_line(None) == "↻ Сброс: не указан"
    assert reset_line(LATER) == "↻ 28 ноября, 08:00 МСК"
    assert reset_line(LATER, NOW) == "↻ 28 ноября, 08:00 МСК · через 1 д 6 ч"


def test_headline_weekly_exhaustion_wins():
    assert headline({"remaining": 90}, {"remaining": 0}) == "🔴 Недельный лимит исчерпан"
    assert headline({"remaining": 0}, {"remaining": 50}) == "🔴 5-часовой лимит исчерпан"
    assert headline({"remaining": 90}, {"remaining": 50}, ["Fable"]) == "🟡 Квота доступна, Fable исчерпан"
    assert headline(None, None) == "⚪ Данные неизвестны"
    assert block("Weekly", None) == ["Weekly", "⚪ Данных нет"]


def test_glmprof_classifies_windows_by_unit_not_order():
    glm = load("glmprof")
    ms = int(LATER.timestamp() * 1000)
    quota = {"level": "lite", "limits": [
        {"type": "TIME_LIMIT", "unit": 5, "number": 1, "percentage": 0, "usage": 100, "remaining": 100},
        {"type": "TOKENS_LIMIT", "unit": 6, "number": 1, "percentage": 100, "nextResetTime": ms},
        {"type": "TOKENS_LIMIT", "unit": 3, "number": 5, "percentage": 0},
    ]}
    text = glm.render_text(quota, None, NOW)
    lines = text.splitlines()
    assert lines[:3] == ["⚡ Z.AI · LITE", "🔴 Недельный лимит исчерпан", "┈"]
    assert lines[3:7] == ["5 hours:", "🟩" * 10, "Осталось 100%", "↻ Сброс: не указан"]
    assert lines[8:12] == ["Weekly", "⬜" * 10, "Осталось 0%", "↻ 28 ноября, 08:00 МСК"]
    assert "🛠 Инструменты · осталось 100/100 запросов" in lines
    assert lines[-1] == "🟢 Свежий API · 02:00 МСК"
    assert "использовано" not in text


def test_glmprof_plan_from_subscription():
    glm = load("glmprof")
    assert glm.plan_name([{"status": "VALID", "productName": "GLM Coding Pro"}], {"level": "lite"}) == "PRO"
    assert glm.plan_name(None, {"level": "lite"}) == "LITE"


def test_claudeprof_separates_scoped_model_limits():
    claude = load("claudeprof")
    reset = LATER.isoformat()
    data = {"limits": [
        {"kind": "session", "percent": 2, "resets_at": reset},
        {"kind": "weekly_all", "percent": 87, "resets_at": reset},
        {"kind": "weekly_scoped", "percent": 100, "resets_at": reset,
         "scope": {"model": {"display_name": "Fable"}}},
    ]}
    lines = claude.render_text(data, NOW, "Claude · Max").splitlines()
    assert lines[:2] == ["⚡ Claude · Max", "🟡 Квота доступна, Fable исчерпан"]
    assert lines[3:7] == ["5 hours:", "🟩" * 9 + "⬜", "Осталось 98%", "↻ 28 ноября, 08:00 МСК · через 1 д 6 ч"]
    assert lines[8:11] == ["Weekly", "🟩" + "⬜" * 9, "Осталось 13%"]
    fable = lines.index("Fable")
    assert lines[fable + 1:fable + 3] == ["⬜" * 10, "Осталось 0%"]


def test_claudeprof_legacy_fields_and_missing_probe(monkeypatch, capsys):
    claude = load("claudeprof")
    text = claude.render_text({"five_hour": {"utilization": 40, "resets_at": LATER.isoformat()}}, NOW)
    assert "Осталось 60%" in text and "⚪ Данных нет" in text
    monkeypatch.delenv("CLAUDEPROF_PROBE", raising=False)
    monkeypatch.delenv("HERMES_COMMAND_ARGS", raising=False)
    claude.main()
    assert "CLAUDEPROF_PROBE" in capsys.readouterr().out
