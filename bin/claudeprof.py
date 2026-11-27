"""/claudeprof — Claude subscription quota card with per-model weekly limits (read-only).

The usage payload comes from a local probe module: set CLAUDEPROF_PROBE to a
Python file that defines ``fetch() -> dict`` returning the Claude usage object
(``limits`` list with ``session`` / ``weekly_all`` / ``weekly_scoped`` kinds, or
the legacy ``five_hour`` / ``seven_day`` fields). Credentials stay inside that
probe; this script only renders. Optional CLAUDEPROF_TITLE overrides the header.
"""
from __future__ import annotations

import importlib.util
import os
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from quota_card import MSK, block, headline, remaining_from_used  # noqa: E402


def load_fetch():
    path = os.environ.get('CLAUDEPROF_PROBE', '').strip()
    if not path:
        raise LookupError('CLAUDEPROF_PROBE not set')
    spec = importlib.util.spec_from_file_location('claudeprof_probe', path)
    if spec is None or spec.loader is None:
        raise LookupError('probe not loadable')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.fetch


def parse_time(value, now: datetime):
    try:
        moment = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    except (TypeError, ValueError):
        return None
    return moment.astimezone(MSK) if moment.tzinfo and moment > now else None


def entry(used, resets_at, now: datetime) -> dict:
    return {'remaining': remaining_from_used(used), 'reset': parse_time(resets_at, now)}


def windows(data: dict, now: datetime):
    """(five_hour, weekly, [(model, window)]) from the usage payload."""
    limits = [x for x in data.get('limits') or [] if isinstance(x, dict)]
    by_kind = {x.get('kind'): x for x in limits}
    five = by_kind.get('session')
    week = by_kind.get('weekly_all')
    five = entry(five.get('percent'), five.get('resets_at'), now) if five else None
    week = entry(week.get('percent'), week.get('resets_at'), now) if week else None
    if five is None and isinstance(data.get('five_hour'), dict):
        five = entry(data['five_hour'].get('utilization'), data['five_hour'].get('resets_at'), now)
    if week is None and isinstance(data.get('seven_day'), dict):
        week = entry(data['seven_day'].get('utilization'), data['seven_day'].get('resets_at'), now)
    scoped = []
    for item in limits:
        if item.get('kind') != 'weekly_scoped':
            continue
        model = ((item.get('scope') or {}).get('model') or {}).get('display_name')
        if model:
            scoped.append((str(model), entry(item.get('percent'), item.get('resets_at'), now)))
    return five, week, scoped


def render_text(data: dict, now: datetime, title: str = 'Claude') -> str:
    five, week, scoped = windows(data, now)
    exhausted = [name for name, w in scoped if w['remaining'] == 0]
    lines = [f'⚡ {title}', headline(five, week, exhausted), '┈']
    lines += block('5 hours:', five, now) + [''] + block('Weekly', week, now)
    for name, win in scoped:
        lines += [''] + block(name, win, now)
    lines += ['┈', f'🟢 Свежий API · {now:%H:%M} МСК']
    return '\n'.join(lines)


def main() -> None:
    if os.environ.get('HERMES_COMMAND_ARGS', '').strip():
        print('Использование: /claudeprof'); return
    title = os.environ.get('CLAUDEPROF_TITLE', '').strip() or 'Claude'
    try:
        data = load_fetch()()
    except LookupError:
        print('Не настроен источник лимитов Claude (CLAUDEPROF_PROBE).'); return
    except Exception as exc:
        print(f'Шлюз {title} занят. Повтори /claudeprof через минуту.' if getattr(exc, 'code', None) == 429
              else f'Не удалось получить лимиты {title}. Свежих данных нет.'); return
    if not isinstance(data, dict):
        print(f'{title} не отдал лимиты. Свежих данных нет.'); return
    print(render_text(data, datetime.now(MSK), title))


if __name__ == '__main__':
    main()
