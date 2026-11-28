"""Shared rendering for provider quota cards (/glmprof, /claudeprof, /gemprof).

Card style: a ten-cell remaining-capacity bar (🟩 filled, ⬜ empty), a separate
«Осталось N%» line and a ↻ reset row in Moscow time. Cells are floored, so 99%
shows nine green cells. Only remaining percentages are shown, never used ones.
"""
from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone

MSK = timezone(timedelta(hours=3))
MONTHS = ['января', 'февраля', 'марта', 'апреля', 'мая', 'июня', 'июля', 'августа',
          'сентября', 'октября', 'ноября', 'декабря']


def remaining_from_used(used):
    """100 - used for a valid 0..100 number; None for anything else (bool included)."""
    if type(used) in (int, float) and math.isfinite(used) and 0 <= used <= 100:
        return 100 - used
    return None


def bar(remaining: float) -> str:
    filled = max(0, min(10, int(remaining // 10)))
    return '🟩' * filled + '⬜' * (10 - filled)


def pct(value: float) -> str:
    return f'{value:.1f}'.removesuffix('.0') + '%'


def time_left(reset: datetime, now: datetime) -> str:
    mins = max(1, math.ceil((reset - now).total_seconds() / 60))
    days, rest = divmod(mins, 1440)
    hours, minutes = divmod(rest, 60)
    if days:
        return f'через {days} д {hours} ч' if hours else f'через {days} д'
    return f'через {hours} ч {minutes:02d} мин' if hours else f'через {minutes} мин'


def reset_line(moment: datetime | None, now: datetime | None = None) -> str:
    """↻ row; with ``now`` it also says how long until the reset."""
    if moment is None:
        return '↻ Сброс: не указан'
    moment = moment.astimezone(MSK)
    line = f'↻ {moment.day} {MONTHS[moment.month - 1]}, {moment:%H:%M} МСК'
    return f'{line} · {time_left(moment, now)}' if now is not None and moment > now else line


def block(title: str, window: dict | None, now: datetime | None = None) -> list[str]:
    """``window`` is {'remaining': float|None, 'reset': datetime|None}."""
    if window is None or window.get('remaining') is None:
        return [title, '⚪ Данных нет']
    return [title, bar(window['remaining']), f"Осталось {pct(window['remaining'])}",
            reset_line(window.get('reset'), now)]


def headline(five: dict | None, week: dict | None, exhausted_scopes: list[str] | None = None) -> str:
    """Weekly exhaustion wins over five-hour availability."""
    if week and week.get('remaining') == 0:
        return '🔴 Недельный лимит исчерпан'
    if five and five.get('remaining') == 0:
        return '🔴 5-часовой лимит исчерпан'
    if any(w and w.get('remaining') is not None for w in (five, week)):
        if exhausted_scopes:
            return f"🟡 Квота доступна, {', '.join(exhausted_scopes)} исчерпан"
        return '🟢 Квота доступна'
    return '⚪ Данные неизвестны'
