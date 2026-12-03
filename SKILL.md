---
name: gptprof-hermes
description: "Public Hermes skill: ChatGPT profile card with Telegram inline buttons showing remaining %, /gptt /mmfast aliases (both persistent --global), autoswitch on limit exhaustion. Callback writes global config.yaml — not just session override."
user-invocable: true
disable-model-invocation: true
command-dispatch: tool
command-tool: gptprof
command-arg-mode: raw
---

# gptprof-hermes

Hermes-native skill for ChatGPT profile management: Telegram card with inline buttons showing **remaining %** per profile, `/gptt` / `/mmfast` quick aliases, and autoswitch when the active profile hits its limit.

## Commands

| Slash | Action |
|-------|--------|
| `/gptprof` | Show profile selection card with inline buttons (remaining % 5h / weekly per button) |
| `/gptt` | Switch to `gpt-5.5` via `openai-codex` provider, **persistent** (`--global`) |
| `/mmfast` | Switch back to `MiniMax-M2.7` with high reasoning, **persistent** (`--global`) |
| `/gptprof status` | Full CLI status via `codex-profile-manager.py status` |
| `/gptprof refresh` | Force-refresh usage cache |
| `/glmprof` | Z.ai GLM Coding Plan quota card (5 hours, Weekly, tool requests); read-only |
| `/claudeprof` | Claude quota card: 5 hours, Weekly and each per-model weekly limit (e.g. Fable) as its own block, with time until each reset; read-only |
| `/gemprof` | Antigravity quota card: separate Gemini and Claude/GPT groups, native `/usage`, no model turn; read-only |
| `/vclaudeprof` | VClaude cabinet units: active remainder, separate queued packages, expiry and concurrency; never Demi usage; read-only |
| `/gptprof autoswitch` | Run autoswitch logic (switches when active 5h or weekly remaining is ≤5%, or OpenAI returns an explicit terminal OAuth error; transient timeout/429/5xx probe errors never count as quota exhaustion) |

## Register existing quota commands across named profiles

Use `bin/register_prof_commands.py --home ~/.hermes` for a dry-run inventory of locally configured `*prof` quick commands. With explicit owner approval, add `--apply --hermes /path/to/managed/hermes`; the native config setter is used for each profile and unrelated values are checked. Add `--all-authorized-chats` only when removing per-command origin pins was explicitly requested and the existing gateway caller policy already protects private quota commands on every enabled transport. That option is not a new caller-authentication gate.

This shares command definitions, not credentials, account registries or model preferences. Conflicting definitions fail closed; identical registrations are skipped. A failure may leave partial native writes, so reconcile their local config backups before retrying. Pass the primary home, never infer it from an arbitrary named profile. Gateway hot reload/restart behavior remains version-specific and is not changed by this helper.

External names such as `/opusprof` and `/qwenprof` are included only if the operator already configured them. Their specialist skills/probes remain external dependencies; this repository does not bundle them or turn cached quota into a live read. Existing `/gptprof` delivery remains at `GPTPROF_CHAT_ID`. See the README for invocation examples and explicit origin-pin semantics.

## VClaude cabinet quota

Render the card with a `⚡` heading, availability status, `┈` separators, a ten-cell remaining-unit bar and `Осталось N%`. Keep the absolute remainder and observation time. For package expiry show its Moscow timestamp and countdown, not a fictional 5h/Weekly reset. Keep queued units outside the active remainder and preserve used units/concurrency. Distinguish no active package, exhausted package and unknown/elapsed expiry. `render(data, now=...)` accepts a fixed clock for deterministic formatting tests.

Use `bin/vclaudeprof.py` with an operator-owned `VCLAUDEPROF_PROBE` exporting `fetch() -> dict` and an explicit private `VCLAUDEPROF_ALLOWED_ORIGIN`. Preserve native caller authorization. The bundled browser helper consumes an already admitted context; it does not connect/launch/login or export cookies. Verify the expected provider account before reading cabinet usage, retain freshness and schema gates, and separate active from waiting units. Never substitute `/opusprof`, Claude/Demi subscription windows or the inference API key as proof of cabinet access. No real account state is bundled. Setup and verification: [VClaude usage](references/vclaude-usage.md).

## How the Card Works

1. `send_buttons.py` reads profile tokens from `$HERMES_HCP/*.json`
2. Locally refreshes expired/near-expired Codex access tokens through OAuth refresh_token rotation
3. Fetches usage from `https://chatgpt.com/backend-api/wham/usage` for each profile in parallel
4. Computes **remaining %** = `100 − used_percent` for both windows
5. Sends a Telegram `InlineKeyboardMarkup` card to `$GPTPROF_CHAT_ID`
6. Each button carries `callback_data: "gptprof:<slug>:<model>"` (e.g. `gptprof:profile3:gpt-5.5`)
7. After pressing a button → recommended `/new` to reset context

## Callback Behavior (critical)

Button presses are handled by **Hermes gateway** (`gateway/platforms/telegram.py`), not by `send_buttons.py`.

On `gptprof:<slug>:<model>` callback, the gateway:

1. Copies `access_token` + `refresh_token` from `~/.hermes/gptprof/profiles/<slug>.json` → `auth.json → codex`
2. **Writes global config.yaml**:
   ```python
   cfg["model"] = model          # e.g. "gpt-5.5"
   cfg["provider"] = "openai-codex"
   ```
   This is equivalent to `/model <model> --provider openai-codex --global`.
3. Sets session override at gateway level
4. Evicts cached agent

**Why this matters:** Without step 2, gateway restarts would reset the model back to the pre-switch default. With step 2, the model is persisted in `config.yaml` and survives restarts.

See `references/callback-behavior.md` for full details.

## Environment Variables

| Variable | Default | Notes |
|----------|---------|-------|
| `TELEGRAM_BOT_TOKEN` | env | Bot token for sending cards |
| `GPTPROF_CHAT_ID` | env | Telegram chat ID for card delivery |
| `HERMES_AUTH` | `/home/hermes/.hermes/auth.json` | Active profile detection |
| `HERMES_CONFIG` | `/home/hermes/.hermes/config.yaml` | Model name display + global persistence |
| `HERMES_HCP` | `~/.hermes/gptprof/profiles` | Profile token directory |
| `GPTPROF_ACCESS_REFRESH_SKEW` | `172800` | Refresh access tokens this many seconds before expiry |
| `GPTPROF_FORCE_REFRESH` | `0` | Set `1` for one-off validation/rotation |
| `GPTPROF_INTEL64_OPENCLAW_SYNC` | `0` | Break-glass import from OpenClaw; not the primary path |
| `GPTPROF_AUTOSWITCH_THRESHOLD` | `5` | Switch when either 5h or weekly remaining is at/below this % |
| `GPTPROF_AUTOSWITCH_STATE` | `/tmp/gptprof_autoswitch_state.json` | Last switch / no-candidate state |

## Profile Token Directory

Tokens live in `$HERMES_HCP/*.json`, one file per profile slug:

```
~/.hermes/gptprof/profiles/
├── profile1.json
├── profile2.json
└── profile3.json
```

Each file must contain an `access_token` key. The active profile is read from `auth.json`'s `codex.profile` field.

## Local Token Refresh

Hermes can maintain its own OAuth tokens without treating OpenClaw as the canonical source:

```bash
/opt/hermes-agent/venv/bin/python3 ~/.local/bin/refresh_profiles.py
/opt/hermes-agent/venv/bin/python3 ~/.local/bin/refresh_profiles.py --force  # validate/rotate now
```

Recommended systemd timer:

```ini
# /etc/systemd/system/gptprof-token-refresh.service
[Service]
Type=oneshot
User=hermes
Environment=GPTPROF_INTEL64_OPENCLAW_SYNC=0
Environment=GPTPROF_ACCESS_REFRESH_SKEW=172800
ExecStart=/opt/hermes-agent/venv/bin/python3 /home/hermes/.local/bin/refresh_profiles.py
```

```ini
# /etc/systemd/system/gptprof-token-refresh.timer
[Timer]
OnBootSec=5min
OnUnitActiveSec=6h
RandomizedDelaySec=15min
Persistent=true
Unit=gptprof-token-refresh.service

[Install]
WantedBy=timers.target
```

`refresh_token_reused` means the refresh token was already stale before this timer owned it; recover via a fresh device-code auth for that profile.

## Autoswitch cron

Run the autoswitch script every 5 minutes if you want automatic profile rotation before a limit is exhausted:

```bash
*/5 * * * * /opt/hermes-agent/venv/bin/python3 ~/.local/bin/gptprof_autoswitch.py
```

Behavior:

- classifies available windows by duration (`<=21600s` for 5h, `>=518400s` for weekly) instead of trusting primary/secondary names;
- switches when either remaining window is `<= GPTPROF_AUTOSWITCH_THRESHOLD` (default `5`);
- also switches on explicit terminal OAuth errors (`token_invalidated`, `token_revoked`, `token_expired`), but not on transient timeout/429/5xx probe failures;
- chooses the healthiest available profile by the lowest remaining percentage across the windows OpenAI actually returned;
- switches **auth only** and does not change the current model/provider route;
- stays silent on no-op, printing stdout only on a switch or when no healthy alternative exists.

## config.yaml quick_commands Setup

```yaml
quick_commands:
  gptt:
    type: alias
    target: /model gpt-5.5 --provider openai-codex --global
  mmfast:
    type: alias
    target: /model MiniMax-M2.7 --provider minimax --global
  gptprof:
    type: exec
    command: /opt/hermes-agent/venv/bin/python3 ~/.local/bin/send_buttons.py
```

Provider quota cards (`bin/glmprof.py`, `bin/claudeprof.py`, `bin/gemprof.py`, shared `bin/quota_card.py`):

```yaml
  glmprof:
    type: exec
    command: GLMPROF_ZAI_CONTAINER=<litellm-container> /usr/bin/python3 ~/gptprof-hermes/bin/glmprof.py
    allowed_origins: [telegram:<owner_chat_id>]
  claudeprof:
    type: exec
    command: CLAUDEPROF_PROBE=<probe.py with fetch()> /usr/bin/python3 ~/gptprof-hermes/bin/claudeprof.py
    allowed_origins: [telegram:<owner_chat_id>]
  gemprof:
    type: exec
    command: /usr/bin/python3 ~/gptprof-hermes/bin/gemprof.py
    timeout_seconds: 60
    allowed_origins: [telegram:<owner_chat_id>]
```

`/glmprof` key source: `ZAI_API_KEY` env, else `ZAI_API_KEY` read from the named container's environment (kept in memory, never printed). Windows are classified by `(type, unit, number)`: `TOKENS_LIMIT` 3/5 = 5 hours, 6/1 = weekly, `TIME_LIMIT` 5/1 = tool requests. `/claudeprof` renders whatever `fetch()` returns; credentials stay in the probe. Card contract: ten-cell bar of remaining capacity (floored), `Осталось N%`, `↻` reset in MSK, remaining only (no used %), weekly exhaustion overrides five-hour availability in the headline. Restrict both with `allowed_origins`; quotas are private.

`/gemprof` calls the fixed native `agy -p /usage --output-format json` with no model turn. Keep credentials in the existing CLI; set `GEMPROF_AGY` to one executable path for your operator-owned wrapper if necessary, and `GEMPROF_TITLE` for the heading. `GEMPROF_ALLOWED_ORIGIN=platform:chat_id:thread_id` optionally restricts the exact topic before any CLI call. Do not copy private auth, proxy credentials, runtime paths or destination IDs into this repository. Gemini and Claude/GPT buckets remain independent; absent windows are omitted, zero stays zero, epoch reset is unset, and expired resets do not prove renewed quota. No scheduler, model switch or CLI installation is performed. See [Antigravity quota card](references/antigravity-quota.md) for setup, schema and timeout boundaries.

**Both aliases use `--global`** — this is what makes them survive gateway restarts. Without `--global`, the switch is session-only and resets on restart.

## Autoswitch Logic

From `codex-profile-manager.py autoswitch`:

- Triggers only when **active profile** hits **≥95%** on either window
- Requires a **healthy spare** (<95% on both windows) to exist
- Schedules a gateway restart after switching so all sessions reload auth
- Safe: if target is also over threshold, no switch happens

## Installation

```bash
# Clone
git clone https://github.com/evgyur/gptprof-hermes.git ~/gptprof-hermes

# Binaries
cp bin/codex-profile-manager.py ~/.local/bin/codex-profile-manager.py
cp bin/send_buttons.py         ~/.local/bin/send_buttons.py
cp bin/refresh_profiles.py     ~/.local/bin/refresh_profiles.py
chmod 700 ~/.local/bin/codex-profile-manager.py
chmod 700 ~/.local/bin/send_buttons.py
chmod 700 ~/.local/bin/refresh_profiles.py

# Add quick_commands to config.yaml (see above)

# Restart gateway
/restart

# Verify no secrets
bash ~/gptprof-hermes/tests/smoke.sh
```

## Security Notes

- Zero secrets in this repo — all tokens are local to the user's machine
- OAuth client ID (`app_EMoamEEZ73f0CkXaXp7hrann`) is public OpenAI application metadata
- Run `bash tests/smoke.sh` to confirm no tokens were accidentally committed

## Upstream

Built on top of [evgyur/gptprof-public](https://github.com/evgyur/gptprof-public) — the sanitized public version of the profile manager CLI (`codex-profile-manager.py`).

## Output Contract

When this skill is invoked, return one of:

- a rendered Telegram profile card from `bin/send_buttons.py`;
- a concise status/autoswitch result from `bin/codex-profile-manager.py` or `bin/gptprof_autoswitch.py`;
- a setup/configuration checklist that keeps all OAuth tokens and Telegram tokens outside git.

`/gptprof` reports only percentages and reset times returned by OpenAI; it never invents a missing 5h or weekly window. Autoswitch stays silent when no action is needed and on transient usage-probe failures. Switch notifications name the old/new profile and exact available quota values; no-candidate alerts distinguish low quota from terminal OAuth failure.

Never print `access_token`, `refresh_token`, Telegram bot tokens, cookies, account IDs, or raw `auth.json` contents in chat output.

## Quick Test Checklist

Before publishing changes:

- [ ] `python3 -m py_compile bin/*.py` passes.
- [ ] `node --check plugin/index.js` passes when Node is available.
- [ ] `bash tests/smoke.sh` passes, including transient-error and terminal-auth decision tests.
- [ ] A healthy profile with 23% remaining does not switch or print an alert.
- [ ] A timeout/429/5xx usage error does not switch or print a quota warning.
- [ ] `token_invalidated` and a real `<=5%` window still trigger failover when a healthier profile exists.
- [ ] Public hygiene scan finds no private operator names, chat IDs, host paths, or real-looking tokens.
- [ ] Any profile examples use placeholders such as `profile1`, not real account slugs or emails.
- [ ] `git diff --check` and the create-skill workflow guard pass before publishing.

## Done Criteria

- [ ] Runtime scripts are portable and configured by env vars (`HERMES_AUTH`, `HERMES_HCP`, `GPTPROF_CHAT_ID`).
- [ ] Public docs describe a generic install, not a private deployment.
- [ ] Live and public autoswitch scripts agree: healthy quota and transient failures stay silent; low quota and terminal OAuth errors can trigger failover.
- [ ] Smoke tests include syntax, decision-semantics, and public-hygiene checks.
- [ ] Repository has no committed OAuth tokens, bot tokens, private keys, personal chat IDs, or private host paths.
