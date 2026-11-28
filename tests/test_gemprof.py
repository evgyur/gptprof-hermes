"""Synthetic Antigravity quota cases; no real account or CLI is contacted."""
from __future__ import annotations

import copy
import importlib.util
import json
import signal
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock

import pytest

spec = importlib.util.spec_from_file_location('gemprof', Path(__file__).resolve().parents[1] / 'bin/gemprof.py')
assert spec and spec.loader
gem = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gem)

NOW = datetime(2030, 1, 1, 12, tzinfo=timezone.utc)
RESET = NOW + timedelta(days=2, hours=3)


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    for key in ('GEMPROF_AGY', 'GEMPROF_ALLOWED_ORIGIN', 'GEMPROF_TITLE',
                'HERMES_COMMAND_ARGS', 'HERMES_ORIGIN_PLATFORM',
                'HERMES_ORIGIN_CHAT_ID', 'HERMES_ORIGIN_THREAD_ID'):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(sys, 'argv', ['gemprof.py'])


def payload():
    return {'status': 'SUCCESS', 'num_turns': 0,
            'usage': {'input_tokens': 0, 'output_tokens': 0, 'total_tokens': 0},
            'command': {'name': 'usage', 'data': {'groups': [
                {'name': 'provider display name', 'buckets': [
                    {'id': 'gemini-weekly', 'window': 'weekly', 'remaining_fraction': 0,
                     'reset_time': RESET.isoformat()},
                    {'id': 'gemini-5h', 'window': '5h', 'remaining_fraction': 1}]}]}}}


def buckets(p):
    return p['command']['data']['groups'][0]['buckets']


def test_group_and_window_order_and_shared_rendering():
    p = payload()
    buckets(p).reverse()
    text = gem.render_text(gem.parse(p), NOW)
    assert text.startswith('⚡ Antigravity\n┈\nGemini')
    assert 'Недельный лимит исчерпан' in text
    assert text.index('5 hours:') < text.index('Weekly')
    assert '🟩' * 10 in text and '⬜' * 10 in text
    assert '3 января, 18:00 МСК · через 2 д 3 ч' in text
    assert 'Осталось 0%' in text and 'Осталось 100%' in text


def test_five_hour_exhaustion():
    p = payload()
    buckets(p)[0]['remaining_fraction'] = 1
    buckets(p)[1]['remaining_fraction'] = 0
    assert '5-часовой лимит исчерпан' in gem.render_text(gem.parse(p), NOW)


def test_missing_five_hour_is_not_weekly():
    p = payload()
    buckets(p).pop()
    assert '5 hours:' not in gem.render_text(gem.parse(p), NOW)


def test_unknown_fraction_preserves_reset():
    p = payload()
    buckets(p).pop()
    buckets(p)[0].pop('remaining_fraction')
    text = gem.render_text(gem.parse(p), NOW)
    assert 'Данные неизвестны' in text and 'Остаток не предоставлен' in text
    assert '3 января, 18:00 МСК' in text
    assert 'Осталось' not in text


@pytest.mark.parametrize('bad', [True, False, '0.5', float('nan'), float('inf'), -0.1, 1.1])
def test_invalid_fractions_fail_closed(bad):
    p = payload()
    buckets(p)[0]['remaining_fraction'] = bad
    with pytest.raises(gem.QuotaError):
        gem.parse(p)


@pytest.mark.parametrize('change', [
    {'status': 'ERROR'}, {'num_turns': 1}, {'num_turns': False},
    {'usage': {'total_tokens': 1}}, {'usage': {}},
    {'command': {'name': 'chat', 'data': {}}},
])
def test_inference_and_bad_envelopes_fail_closed(change):
    p = payload()
    p.update(change)
    with pytest.raises(gem.QuotaError):
        gem.parse(p)


def test_duplicate_and_unknown_and_conflicting_windows():
    p = payload()
    buckets(p).append(copy.deepcopy(buckets(p)[0]))
    with pytest.raises(gem.QuotaError):
        gem.parse(p)
    for change in ({'id': 'gemini-monthly'}, {'window': '5h'}, {'id': 'unknown-weekly'}):
        p = payload()
        buckets(p)[0].update(change)
        with pytest.raises(gem.QuotaError):
            gem.parse(p)


def test_disabled_is_not_exhaustion():
    p = payload()
    buckets(p)[0]['disabled'] = True
    text = gem.render_text(gem.parse(p), NOW)
    assert 'Ограничение отключено Google' in text
    assert 'лимит исчерпан' not in text


def test_epoch_and_bad_reset():
    assert gem.reset_time('1970-01-01T00:00:00Z') is None
    assert gem.reset_time(None) is None
    for value in ('2030-01-02T10:00:00', 'not-a-date', 123):
        with pytest.raises(gem.QuotaError):
            gem.reset_time(value)


def test_past_reset_not_claimed_available():
    p = payload()
    buckets(p)[0].update(remaining_fraction=1, reset_time=(NOW-timedelta(days=1)).isoformat())
    text = gem.render_text(gem.parse(p), NOW)
    assert 'обновление квоты не подтверждено' in text
    assert 'квота доступна' not in text


def test_other_model_group_independent_and_unstarted_reset():
    p = payload()
    p['command']['data']['groups'].insert(0, {'buckets': [
        {'id': '3p-5h', 'window': '5h', 'remaining_fraction': .99,
         'reset_time': '1970-01-01T00:00:00Z'},
        {'id': '3p-weekly', 'window': 'weekly', 'remaining_fraction': 1}]})
    text = gem.render_text(gem.parse(p), NOW)
    assert text.index('Gemini') < text.index('Claude / GPT')
    assert '🟩'*9+'⬜' in text and 'Осталось 99%' in text
    assert '1970' not in text


def test_executable_is_one_path_and_fixed_builtin(monkeypatch):
    assert gem.quota_command() == ['agy', '-p', '/usage', '--output-format', 'json']
    monkeypatch.setenv('GEMPROF_AGY', '/operator path/proxy-agy')
    assert gem.quota_command() == ['/operator path/proxy-agy', '-p', '/usage', '--output-format', 'json']


def test_origin_and_args_rejected_without_fetch(monkeypatch, capsys):
    fetch = Mock()
    monkeypatch.setattr(gem, 'fetch', fetch)
    monkeypatch.setenv('GEMPROF_ALLOWED_ORIGIN', 'telegram:example:quota-topic')
    gem.main()
    assert 'недоступна' in capsys.readouterr().out
    monkeypatch.setenv('HERMES_ORIGIN_PLATFORM', 'telegram')
    monkeypatch.setenv('HERMES_ORIGIN_CHAT_ID', 'example')
    monkeypatch.setenv('HERMES_ORIGIN_THREAD_ID', 'quota-topic')
    monkeypatch.setenv('HERMES_COMMAND_ARGS', 'refresh')
    gem.main()
    assert 'Использование: /gemprof' in capsys.readouterr().out
    monkeypatch.delenv('HERMES_COMMAND_ARGS')
    monkeypatch.setattr(sys, 'argv', ['gemprof.py', 'other'])
    gem.main()
    assert 'Использование: /gemprof' in capsys.readouterr().out
    fetch.assert_not_called()


def test_main_uses_operator_title_and_sanitizes_failures(monkeypatch, capsys):
    monkeypatch.setenv('GEMPROF_TITLE', 'Antigravity · example')
    monkeypatch.setattr(gem, 'fetch', lambda: payload())
    gem.main()
    assert '⚡ Antigravity · example' in capsys.readouterr().out
    monkeypatch.setattr(gem, 'fetch', Mock(side_effect=RuntimeError('private-sentinel')))
    gem.main()
    out = capsys.readouterr().out
    assert 'Свежих данных нет' in out and 'private-sentinel' not in out


def test_collector_fixed_command_and_no_stderr(monkeypatch):
    proc = Mock(returncode=0)
    proc.communicate.return_value = (json.dumps(payload()).encode(), None)
    popen = Mock(return_value=proc)
    monkeypatch.setattr(gem.subprocess, 'Popen', popen)
    assert gem.fetch() == payload()
    assert popen.call_args.args[0] == gem.quota_command()
    assert popen.call_args.kwargs['stdin'] == subprocess.DEVNULL
    assert popen.call_args.kwargs['stderr'] == subprocess.DEVNULL
    assert popen.call_args.kwargs['start_new_session'] == (gem.os.name == 'posix')


@pytest.mark.parametrize('raw,code', [(b'not-json', 0), (b'{}', 2), (b'', 0)])
def test_collector_errors_are_symbolic(monkeypatch, raw, code):
    proc = Mock(returncode=code)
    proc.communicate.return_value = (raw, None)
    monkeypatch.setattr(gem.subprocess, 'Popen', Mock(return_value=proc))
    with pytest.raises(gem.QuotaError):
        gem.fetch()


def test_collector_size_limit(monkeypatch):
    proc = Mock(returncode=0)
    proc.communicate.return_value = (b'x' * (gem.MAX_BYTES+1), None)
    monkeypatch.setattr(gem.subprocess, 'Popen', Mock(return_value=proc))
    with pytest.raises(gem.QuotaError, match='quota_size'):
        gem.fetch()


@pytest.mark.skipif(gem.os.name != 'posix', reason='POSIX process-group contract')
def test_timeout_kills_process_group(monkeypatch):
    proc = Mock(pid=12345)
    proc.communicate.side_effect = [subprocess.TimeoutExpired('fixture', 45), (b'', None)]
    monkeypatch.setattr(gem.subprocess, 'Popen', Mock(return_value=proc))
    kill = Mock()
    monkeypatch.setattr(gem.os, 'killpg', kill)
    with pytest.raises(subprocess.TimeoutExpired):
        gem.fetch()
    kill.assert_called_once_with(12345, signal.SIGKILL)
    assert proc.communicate.call_count == 2
