#!/usr/bin/env python3
"""Share configured *prof quick commands across one Hermes owner's profiles.

Dry-run by default. Configuration is read locally, never exported. Account
stores, credentials, runtime owners and unrelated settings are not copied.
"""
from __future__ import annotations

import argparse
import copy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import yaml


def profiles(home: Path) -> list[Path]:
    home = home.expanduser().resolve()
    result = [home]
    parent = home / 'profiles'
    if parent.is_dir():
        for path in sorted(parent.iterdir()):
            if path.is_symlink():
                continue
            if path.is_dir() and (path / 'config.yaml').is_file():
                result.append(path)
    for path in result:
        config = path / 'config.yaml'
        if config.is_symlink() or not config.is_file():
            raise ValueError('Each selected profile must have a regular config.yaml')
    return result


def read_config(home: Path) -> dict:
    data = yaml.safe_load((home / 'config.yaml').read_text()) or {}
    if not isinstance(data, dict):
        raise ValueError('Config must be a mapping')
    quick = data.get('quick_commands') or {}
    if not isinstance(quick, dict):
        raise ValueError('quick_commands must be a mapping')
    return data


def discover(configs: list[dict], all_authorized_chats: bool = False) -> dict:
    commands = {}
    for config in configs:
        for name, value in (config.get('quick_commands') or {}).items():
            if not isinstance(name, str) or not name.endswith('prof'):
                continue
            if not isinstance(value, dict) or value.get('type') not in {'exec', 'alias', 'shell'}:
                raise ValueError('Unsupported prof command definition: ' + name)
            item = copy.deepcopy(value)
            if all_authorized_chats:
                item.pop('allowed_origins', None)
            if name in commands and commands[name] != item:
                raise ValueError('Conflicting prof definitions; reconcile locally first: ' + name)
            commands[name] = item
    if not commands:
        raise ValueError('No existing *prof quick commands found')
    return commands


def unrelated(config: dict, commands: dict) -> dict:
    result = copy.deepcopy(config)
    # The native writer may upgrade its schema marker. Behavioral values must
    # remain unchanged; do not copy a fully merged/default-filled config.
    result.pop('_config_version', None)
    quick = result.get('quick_commands') or {}
    for name in commands:
        quick.pop(name, None)
    if quick:
        result['quick_commands'] = quick
    else:
        result.pop('quick_commands', None)
    return result


def register(homes: list[Path], configs: list[dict], commands: dict, hermes: str) -> list[dict]:
    results = []
    for home, before in zip(homes, configs):
        for name, value in commands.items():
            actual = read_config(home)
            if (actual.get('quick_commands') or {}).get(name) == value:
                continue
            if unrelated(actual, commands) != unrelated(before, commands):
                raise RuntimeError('Concurrent unrelated config change; stopped before next write')
            completed = subprocess.run(
                [hermes, 'config', 'set', 'quick_commands.' + name, json.dumps(value, ensure_ascii=False)],
                env={**os.environ, 'HERMES_HOME': str(home)},
                capture_output=True, text=True, timeout=30,
            )
            if completed.returncode:
                # A CLI error can include locally configured command text.
                raise RuntimeError('Native config setter failed; inspect local config backups')
            if (read_config(home).get('quick_commands') or {}).get(name) != value:
                raise RuntimeError('Native setter readback mismatch')
        actual = read_config(home)
        if unrelated(actual, commands) != unrelated(before, commands):
            raise RuntimeError('Unrelated settings changed; inspect native config backups')
        results.append({'profile': home.name, 'commands': sorted(commands)})
    return results


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--home', type=Path, default=Path(os.environ.get('HERMES_HOME', '~/.hermes')),
                        help='Primary home, not an individual named-profile home')
    parser.add_argument('--all-authorized-chats', action='store_true',
                        help='Explicitly remove per-command allowed_origins; existing gateway caller/chat policy still applies')
    parser.add_argument('--apply', action='store_true', help='Write through the native Hermes config setter')
    parser.add_argument('--hermes', default=shutil.which('hermes'), help='Existing managed Hermes executable')
    args = parser.parse_args(argv)
    try:
        homes = profiles(args.home)
        configs = [read_config(home) for home in homes]
        commands = discover(configs, args.all_authorized_chats)
        report = {'apply': args.apply, 'profiles': len(homes), 'commands': sorted(commands),
                  'registrations': len(homes) * len(commands),
                  'remove_origin_pins': args.all_authorized_chats,
                  'caller_authorization_changed': False}
        if args.apply:
            if not args.hermes:
                raise ValueError('Provide the existing managed --hermes executable')
            register(homes, configs, commands, args.hermes)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, RuntimeError, yaml.YAMLError, subprocess.TimeoutExpired) as exc:
        # YAML parse and subprocess errors may contain private config bodies.
        print(json.dumps({'ok': False, 'error_type': type(exc).__name__,
                          'message': 'Registration stopped. Inspect the local definitions/native backups; completed writes may remain.'}))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
