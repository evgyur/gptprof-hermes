"""/gemprof: read-only Antigravity quota card from native agy /usage.

Credentials remain owned by the configured CLI or operator-supplied wrapper.
No OAuth reading, model prompt, account switching, scheduler or systemd dependency.
"""
from __future__ import annotations

import json
import math
import os
import signal
import subprocess
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from quota_card import MSK, bar, pct, reset_line  # noqa: E402

GROUPS = {'gemini': 'Gemini · Hydrogen / Flash', '3p': 'Claude / GPT'}
WINDOWS = {'5h': '5 hours:', 'weekly': 'Weekly'}
MAX_BYTES = 262144
TIMEOUT = 45

class QuotaError(ValueError):
    """Symbolic error only; never expose upstream stdout/stderr or credentials."""

def reset_time(value):
    if value is None:
        return None
    if not isinstance(value, str):
        raise QuotaError('quota_reset')
    try:
        moment = datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError:
        raise QuotaError('quota_reset') from None
    if moment.tzinfo is None:
        raise QuotaError('quota_reset')
    # Native agy uses the Unix epoch as an unset/not-started sentinel.
    return None if moment.timestamp() <= 0 else moment.astimezone(MSK)

def parse(payload):
    if not isinstance(payload, dict) or payload.get('status') != 'SUCCESS':
        raise QuotaError('quota_envelope')
    if type(payload.get('num_turns')) is not int or payload['num_turns'] != 0:
        raise QuotaError('unexpected_model_turn')
    usage = payload.get('usage')
    if not isinstance(usage, dict) or not usage or any(type(v) not in (int, float) or v != 0 for v in usage.values()):
        raise QuotaError('unexpected_token_usage')
    command = payload.get('command')
    if not isinstance(command, dict) or command.get('name') != 'usage':
        raise QuotaError('quota_command')
    data = command.get('data')
    groups = data.get('groups') if isinstance(data, dict) else None
    if not isinstance(groups, list) or not groups:
        raise QuotaError('quota_groups')
    parsed = {}
    for group in groups:
        buckets = group.get('buckets') if isinstance(group, dict) else None
        if not isinstance(buckets, list) or not buckets:
            raise QuotaError('quota_buckets')
        for bucket in buckets:
            if not isinstance(bucket, dict):
                raise QuotaError('quota_bucket')
            key = bucket.get('id')
            if not isinstance(key, str) or '-' not in key:
                raise QuotaError('quota_window')
            prefix, window = key.rsplit('-', 1)
            if prefix not in GROUPS or window not in WINDOWS or bucket.get('window') != window:
                raise QuotaError('quota_window')
            windows = parsed.setdefault(prefix, {})
            if window in windows:
                raise QuotaError('quota_duplicate')
            fraction = bucket.get('remaining_fraction')
            if fraction is not None and (type(fraction) not in (int, float) or not math.isfinite(fraction) or not 0 <= fraction <= 1):
                raise QuotaError('quota_fraction')
            disabled = bucket.get('disabled', False)
            if type(disabled) is not bool:
                raise QuotaError('quota_disabled')
            windows[window] = {'remaining': None if fraction is None else fraction * 100,
                               'reset': reset_time(bucket.get('reset_time')), 'disabled': disabled}
    return parsed

def state(windows, now):
    active = {k: v for k, v in windows.items() if not v['disabled']}
    if any(v['reset'] and v['reset'] <= now for v in active.values()):
        return '⚪ Время сброса прошло — обновление квоты не подтверждено'
    if active.get('weekly', {}).get('remaining') == 0:
        return '🔴 Недельный лимит исчерпан'
    if active.get('5h', {}).get('remaining') == 0:
        return '🔴 5-часовой лимит исчерпан'
    if active and all(v['remaining'] is not None for v in active.values()):
        return '🟢 По данным Google квота доступна'
    return '⚪ Данные неизвестны'


def quota_command():
    """One executable path, never a shell expression or user-supplied prompt."""
    executable = os.environ.get('GEMPROF_AGY', '').strip() or 'agy'
    return [executable, '-p', '/usage', '--output-format', 'json']


def stop_process(proc):
    # A timeout also terminates CLI descendants in its POSIX process group.
    if os.name == 'posix':
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    elif proc.poll() is None:
        proc.kill()
    proc.communicate(timeout=3)


def fetch():
    proc = subprocess.Popen(quota_command(), stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            start_new_session=(os.name == 'posix'))
    try:
        raw, _ = proc.communicate(timeout=TIMEOUT)
    except BaseException:
        stop_process(proc)
        raise
    if proc.returncode:
        raise QuotaError('quota_unavailable')
    if not raw or len(raw) > MAX_BYTES:
        raise QuotaError('quota_size')
    try:
        return json.loads(raw)
    except (ValueError, UnicodeError):
        raise QuotaError('quota_json') from None


def window_block(title, entry, now):
    lines = [title]
    remaining = entry['remaining']
    if entry['disabled']:
        lines.append('⚪ Ограничение отключено Google')
    elif remaining is None:
        lines.append('⚪ Остаток не предоставлен')
    else:
        lines += [bar(remaining), 'Осталось ' + pct(remaining)]
    moment = entry['reset']
    lines.append(reset_line(moment, now) + (' · время прошло' if moment and moment <= now else ''))
    return lines


def render_text(groups, now, title='Antigravity'):
    lines = ['⚡ ' + title]
    for prefix in GROUPS:
        if prefix not in groups:
            continue
        windows = groups[prefix]
        lines += ['┈', GROUPS[prefix], state(windows, now)]
        for window, label in WINDOWS.items():
            if window in windows:
                lines += [''] + window_block(label, windows[window], now)
    lines += ['┈', f'🟢 Свежие данные Google · {now:%d.%m, %H:%M} МСК']
    return '\n'.join(lines)


def origin_allowed():
    expected = os.environ.get('GEMPROF_ALLOWED_ORIGIN', '').strip()
    if not expected:
        return True
    keys = ('PLATFORM', 'CHAT_ID', 'THREAD_ID')
    return expected == ':'.join(os.environ.get('HERMES_ORIGIN_' + key, '') for key in keys)


def main():
    if not origin_allowed():
        print('Команда недоступна в этом чате или теме.'); return
    if os.environ.get('HERMES_COMMAND_ARGS', '').strip() or len(sys.argv) > 1:
        print('Использование: /gemprof'); return
    title = os.environ.get('GEMPROF_TITLE', '').strip() or 'Antigravity'
    try:
        groups = parse(fetch())
        print(render_text(groups, datetime.now(MSK), title))
    except Exception:
        print('⚠️ Antigravity не отдал проверенные лимиты. Свежих данных нет.')


if __name__ == '__main__':
    main()
