"""Read-only VClaude units card; never Claude/Demi subscription windows.

VCLAUDEPROF_PROBE names trusted local Python exposing fetch() -> cabinet dict.
The probe owns its existing authentication; no secrets are imported here.
"""
from __future__ import annotations
import importlib.util
import os
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from vclaude_usage import normalize,render

def allowed_origin(environ=None):
    env=os.environ if environ is None else environ
    expected=env.get('VCLAUDEPROF_ALLOWED_ORIGIN','').strip()
    platform=env.get('HERMES_ORIGIN_PLATFORM','')
    chat=env.get('HERMES_ORIGIN_CHAT_ID','')
    if not expected or not platform or not chat:return False
    exact=f'{platform}:{chat}'
    thread=env.get('HERMES_ORIGIN_THREAD_ID','')
    return expected==exact or bool(thread and expected==exact+':'+thread)

def load_fetch():
    value=os.environ.get('VCLAUDEPROF_PROBE','').strip()
    if not value:raise LookupError('probe_not_configured')
    path=Path(value).expanduser()
    if not path.is_absolute() or not path.is_file():raise LookupError('probe_not_loadable')
    spec=importlib.util.spec_from_file_location('vclaudeprof_external_probe',path)
    if spec is None or spec.loader is None:raise LookupError('probe_not_loadable')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    fetch=getattr(module,'fetch',None)
    if not callable(fetch):raise LookupError('probe_missing_fetch')
    return fetch

def main():
    if not allowed_origin():
        print('VClaude: команда недоступна в этом origin. Настройте VCLAUDEPROF_ALLOWED_ORIGIN.');return
    if os.environ.get('HERMES_COMMAND_ARGS','').strip():
        print('Использование: /vclaudeprof');return
    try:usage=normalize(load_fetch()())
    except LookupError:
        print('VClaude: не настроен источник кабинета (VCLAUDEPROF_PROBE).');return
    except Exception:
        print('VClaude: свежий остаток получить не удалось. Данные Demi не используются.');return
    print(render(usage))
if __name__=='__main__':main()
