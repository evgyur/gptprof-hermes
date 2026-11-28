# Antigravity quota card (`/gemprof`)

`bin/gemprof.py` renders the built-in Antigravity CLI usage result. It does not use a Gemini API key or send a model prompt. The account, OAuth refresh, network route and proxy remain owned by the existing CLI or your wrapper.

## Prerequisites

Python 3.10+ and an already authenticated Antigravity CLI supporting:

```sh
agy -p /usage --output-format json
```

The official [Models & Quota documentation](https://antigravity.google/docs/cli/commands/usage) describes `/usage` (alias `/quota`). The card requires a JSON `SUCCESS` envelope, `command.name=usage`, zero `num_turns` and zero token counters. Unsupported or unsuccessful responses are shown as unavailable, not as zero remaining quota. No fallback prompt is attempted.

Keep `gemprof.py` beside `quota_card.py`. No additional Python dependencies are needed.

## Configuration

```sh
python3 ~/gptprof-hermes/bin/gemprof.py
```

Optional environment variables:

| Variable | Purpose |
| --- | --- |
| `GEMPROF_AGY` | One executable path, default `agy` from `PATH`. May be a trusted operator wrapper accepting the same CLI arguments; never a shell expression or command plus flags. |
| `GEMPROF_TITLE` | Card heading, default `Antigravity`. Do not put credentials or account identifiers in a shared heading. |
| `GEMPROF_ALLOWED_ORIGIN` | Exact `platform:chat_id:thread_id` match against Hermes' `HERMES_ORIGIN_*`. For DMs the final thread component is empty. If unset, standalone CLI use is allowed. |

For an isolated account, point `GEMPROF_AGY` at its existing wrapper. That wrapper must retain its own HOME/auth source, proxy and fail-closed network rules. Wrappers that launch external service units must bound those units themselves: a local process group cannot terminate an independently supervised service.

Example quick command (replace placeholders with your approved private destination):

```yaml
quick_commands:
  gemprof:
    type: exec
    command: GEMPROF_AGY=~/.local/bin/account-agy GEMPROF_ALLOWED_ORIGIN=telegram:<owner_chat_id>:<thread_id> /usr/bin/python3 ~/gptprof-hermes/bin/gemprof.py
    timeout_seconds: 60
    allowed_origins: [telegram:<owner_chat_id>]
```

Use Hermes' native configuration tooling for the intended profile. The script rejects command arguments and performs the optional origin check before contacting the CLI. This repository does not install a background watcher or alter an existing quick-command deployment.

## Data semantics

The current schema identifies model groups by bucket prefixes `gemini` and `3p`, and windows by `5h` or `weekly`. IDs and declared windows must agree; duplicates and unknown windows fail closed. Group display text and array order are not classification keys.

Only provider-returned windows are shown. In particular, a weekly-only Gemini response must not create a fictitious five-hour row. `remaining_fraction=0` is genuine exhaustion; a missing fraction stays unknown while its reset is still displayed. Fractions must be finite numbers in `[0, 1]`, not booleans.

The Unix epoch reset sentinel means "not specified". An already elapsed reset does not prove renewed quota; the card explicitly marks that state unconfirmed. A disabled bucket is not exhaustion. Group quotas are displayed independently, and weekly exhaustion takes precedence over available five-hour quota within that group.

The collector has a 45-second timeout and a response-size check. On POSIX it starts a separate process group and terminates that group on timeout/interruption; on other systems it terminates the direct process. Native stderr, raw quota responses and credentials are not printed or persisted. The CLI can refresh its own metadata/auth cache as part of its normal operation.

Quota availability is a backend reading, not proof that a particular model can generate. Telegram delivery must be exercised separately from script/dispatcher tests.

## Verification

```sh
python3 -m pytest -q tests/test_gemprof.py tests/test_quota_cards.py tests/test_usage_windows.py
bash tests/smoke.sh
```

Tests use synthetic envelopes and mocked processes, not live credentials. Cover zero and missing windows, swapped ordering, independent model groups, invalid fractions, disabled buckets, past/unset resets, rejection of inference envelopes, origin/argument gating, fixed CLI arguments, sanitized failures and process-group timeout cleanup.
