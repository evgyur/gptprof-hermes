"""/glmprof — Z.ai GLM Coding Plan quota card (read-only).

Key source, in order:
  1. ZAI_API_KEY in the environment;
  2. ZAI_API_KEY from a running container: GLMPROF_ZAI_CONTAINER=<name>
     (for a LiteLLM router that already holds the key).
The key stays in memory; nothing is printed, written or changed.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from quota_card import MSK, block, headline, pct, remaining_from_used  # noqa: E402

QUOTA_URL = 'https://api.z.ai/api/monitor/usage/quota/limit'
SUBSCRIPTION_URL = 'https://api.z.ai/api/biz/subscription/list'


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None  # Never forward the bearer outside the fixed endpoint.


def read_key() -> str:
    key = os.environ.get('ZAI_API_KEY', '').strip()
    if key:
        return key
    container = os.environ.get('GLMPROF_ZAI_CONTAINER', '').strip()
    if not container:
        raise LookupError('no key source')
    out = subprocess.run(['docker', 'inspect', '--format', '{{json .Config.Env}}', container],
                         capture_output=True, text=True, check=True, timeout=12).stdout
    for item in json.loads(out):
        name, _, value = item.partition('=')
        if name == 'ZAI_API_KEY' and value:
            return value
    raise LookupError('ZAI_API_KEY not configured')


def get(url: str, key: str):
    request = urllib.request.Request(url, headers={
        'Authorization': 'Bearer ' + key, 'Accept': 'application/json', 'User-Agent': 'Mozilla/5.0'})
    with urllib.request.build_opener(NoRedirect()).open(request, timeout=15) as response:
        raw = response.read(262145)
    if len(raw) > 262144:
        raise ValueError('response too large')
    body = json.loads(raw)
    if not isinstance(body, dict) or body.get('success') is False or 'data' not in body:
        raise ValueError('bad envelope')
    return body['data']


def ms_to_msk(value):
    if type(value) not in (int, float) or value <= 0:
        return None
    try:
        return datetime.fromtimestamp(value / 1000, MSK)
    except (OverflowError, OSError, ValueError):
        return None


def window(limits, kind, unit, number):
    """Classify by (type, unit, number), never by array order."""
    for item in limits:
        if isinstance(item, dict) and (item.get('type'), item.get('unit'), item.get('number')) == (kind, unit, number):
            return {'remaining': remaining_from_used(item.get('percentage')),
                    'reset': ms_to_msk(item.get('nextResetTime')), 'raw': item}
    return None


def plan_name(subscriptions, quota) -> str:
    active = [s for s in subscriptions or [] if isinstance(s, dict) and s.get('status') == 'VALID']
    if active:
        name = str(active[0].get('productName') or '').replace('GLM Coding', '').strip()
        if name:
            return name.upper()
    return str(quota.get('level') or '?').upper()


def render_text(quota: dict, subscriptions, now: datetime) -> str:
    limits = quota.get('limits') or []
    five = window(limits, 'TOKENS_LIMIT', 3, 5)
    week = window(limits, 'TOKENS_LIMIT', 6, 1)
    tools = window(limits, 'TIME_LIMIT', 5, 1)
    lines = [f'⚡ Z.AI · {plan_name(subscriptions, quota)}', headline(five, week), '┈']
    lines += block('5 hours:', five) + [''] + block('Weekly', week) + ['┈']
    if tools:
        total, left = tools['raw'].get('usage'), tools['raw'].get('remaining')
        if type(total) is int and type(left) is int:
            lines.append(f'🛠 Инструменты · осталось {left}/{total} запросов')
        elif tools['remaining'] is not None:
            lines.append(f"🛠 Инструменты · осталось {pct(tools['remaining'])}")
    lines.append(f'🟢 Свежий API · {now:%H:%M} МСК')
    return '\n'.join(lines)


def main() -> None:
    if os.environ.get('HERMES_COMMAND_ARGS', '').strip():
        print('Использование: /glmprof'); return
    try:
        key = read_key()
    except Exception:
        print('Не нашёл ключ Z.ai (ZAI_API_KEY или GLMPROF_ZAI_CONTAINER). Свежих данных нет.'); return
    try:
        quota = get(QUOTA_URL, key)
    except urllib.error.HTTPError as exc:
        print('Z.ai ограничил запросы. Повтори /glmprof через минуту.' if exc.code == 429
              else f'Z.ai не отдаёт лимиты (HTTP {exc.code}). Свежих данных нет.'); return
    except Exception:
        print('Не удалось получить лимиты Z.ai. Свежих данных нет.'); return
    try:
        subscriptions = get(SUBSCRIPTION_URL, key)
    except Exception:
        subscriptions = None  # Plan name degrades to the quota level.
    quota = quota if isinstance(quota, dict) else {}
    if not isinstance(quota.get('limits'), list) or not quota['limits']:
        print('Z.ai не сообщил ни одного окна лимитов.'); return
    print(render_text(quota, subscriptions if isinstance(subscriptions, list) else None, datetime.now(MSK)))


if __name__ == '__main__':
    main()
