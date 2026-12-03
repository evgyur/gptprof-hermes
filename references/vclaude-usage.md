# VClaude usage: `/vclaudeprof`

This is VClaude cabinet quota, not Claude/Demi subscription usage. It reports
provider **units**, the active package remainder, a separate waiting-package
reserve, request concurrency and package expiry. It does not invent five-hour or
weekly windows, token totals, reset times or availability from a failed read.

## Portable components

* `bin/vclaudeprof.py`: private-origin guard, trusted local probe loader and card.
* `bin/vclaude_usage.py`: bounded freshness/schema checks and active/waiting
  package normalization. Missing mandatory fields or unknown states fail closed.
* `bin/vclaude_browser_probe.py`: read-only cabinet collection from an already
  admitted Playwright-compatible context. It verifies the expected provider
  account with `/api/auth/session` **before** reading `/api/cabinet/tariff`, strips
  unrelated account/payment fields and closes only the page it creates.

The inference API key is not assumed to authorize the cabinet API. Retain the
existing browser/profile/account owner; do not launch another login session,
copy cookies, scrape passwords or adopt an unrelated account to make the probe
work. No browser, Playwright installation, Relay implementation, profile,
credentials or login state is bundled here.

## Configure a trusted local probe

`VCLAUDEPROF_PROBE` must be an absolute path to operator-owned Python with
`fetch() -> dict`. It returns the provider cabinet fields `limit_units`,
`used_units`, `parallel_requests`, `generated_at` (timezone-aware),
`nearest_expiry` (timezone-aware or null), and `connections` (including each
package's `state`, `limit_units` and `used_units`). `generated_at` must be recent;
missing/expired/malformed data is not zero quota and is not shown as fresh.

When the existing browser owner is Relay or another admitted task runner, use
`fetch_from_context(context, expected_account)` **inside that owner's verified
execution**. The `context` must come from its canonical validated binding, not
an arbitrary CDP endpoint. Keep the expected account in private local config.
Have the local `fetch()` delegate to that runner, verify its fresh result and
return the minimized payload. Do not copy a live task manifest into Git.

```python
# Inside the existing browser owner's verified task; not a new browser launcher.
from vclaude_browser_probe import fetch_from_context
from vclaude_usage import normalize

# supplied by the existing owner, never guessed or discovered across profiles:
# context, expected_account
payload = fetch_from_context(context, expected_account)
usage = normalize(payload)
```

Direct-provider probes may also return the same cabinet schema if the provider
explicitly authorizes that access. This package does not promise a public
key-authenticated quota endpoint or attempt login/re-authentication itself.

## Hermes quick command

Use the existing native config writer. Example placeholders must be replaced
with your own paths and private approved destination; no real chat/account is
included:

```yaml
quick_commands:
  vclaudeprof:
    type: exec
    command: VCLAUDEPROF_PROBE=/absolute/private/usage_probe.py VCLAUDEPROF_ALLOWED_ORIGIN=telegram:<owner_chat_id>:<topic_id> /usr/bin/python3 /absolute/gptprof-hermes/bin/vclaudeprof.py
    timeout_seconds: 120
    allowed_origins: [telegram:<owner_chat_id>:<topic_id>]
```

A chat-only `VCLAUDEPROF_ALLOWED_ORIGIN=telegram:<owner_chat_id>` also works when
all its topics are explicitly authorized. The entrypoint refuses a missing or
mismatched origin **before importing the probe**. This origin pin is not sender
authorization: retain native gateway admin/user access checks. Invocation prints
the card for the gateway to return to the requesting origin; it never sends a
second Telegram message or uses a configured shared team destination.

Authentication expiry, browser unavailability, wrong-account readback or a
schema/freshness error returns an unavailable message. There is no Demi
fallback, model call, account switch, scheduler, billing change or auto-login.
To run a local smoke, pass only the trusted gateway's real origin metadata and
an existing authorized probe; do not put account secrets on a command line.

## Verification

```bash
python3 -B -m unittest discover -s tests -p 'test_vclaude*.py' -v
```

Offline fixtures use invented accounts and quota values. They exercise active
versus waiting capacity, missing/invalid data, stale/future timestamps,
overuse, origin denial before probe import, wrong-account refusal before quota
fetch, payload minimization and cleanup on navigation/auth failure. They are
not provider billing measurements or proof of a user's browser session.
