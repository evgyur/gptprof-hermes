# gptprof-hermes

**Public Hermes skill** для управления ChatGPT-профилями через Telegram-кнопки, `/gptt` / `/mmfast` алиасы, и автоматическое переключение при исчерпании лимита.

![gptprof Telegram profile switcher UI](assets/gptprof-telegram-status.jpg)

---

## 🇷🇺 Русский

### Зачем этот скилл

`gptprof-hermes` — Hermes-нативная обёртка вокруг [gptprof-public](https://github.com/evgyur/gptprof-public) (codex-profile-manager.py). Показывает карточку профиля с **inline-кнопками**, где на каждой кнопке — остаток % по 5-часовому и недельному окну.

### Возможности

| Команда | Что делает |
|---------|-----------|
| `/gptprof` | Карточка профиля с кнопками (остаток % 5ч / нед) |
| `/gptt` | Быстрый переход на `gpt-5.5` через Codex, **persistent** (`--global`) |
| `/mmfast` | Переключает обратно на MiniMax-M2.7 (high reasoning), **persistent** (`--global`) |
| Autoswitch | Автоматически переезжает на самый здоровый профиль, если у текущего 5ч или неделя ≤5% остатка |
| `/glmprof` | Карточка остатка Z.ai GLM Coding Plan: 5 hours, Weekly, инструменты |
| `/claudeprof` | Карточка остатка Claude: 5 hours, Weekly и отдельные недельные лимиты по моделям |
| `/gemprof` | Остаток Antigravity: отдельные группы Gemini и Claude/GPT, только окна, возвращённые Google |
| `/vclaudeprof` | Остаток юнитов VClaude: активный пакет отдельно от очереди, только свой кабинет; не Demi |

### Установка

```bash
# 1. Склонировать репозиторий
git clone https://github.com/evgyur/gptprof-hermes.git ~/gptprof-hermes

# 2. Скопировать бинарники
cp bin/codex-profile-manager.py ~/.local/bin/codex-profile-manager.py
cp bin/send_buttons.py         ~/.local/bin/send_buttons.py
cp bin/refresh_profiles.py     ~/.local/bin/refresh_profiles.py
cp bin/gptprof_autoswitch.py   ~/.local/bin/gptprof_autoswitch.py
chmod 700 ~/.local/bin/codex-profile-manager.py
chmod 700 ~/.local/bin/send_buttons.py
chmod 700 ~/.local/bin/refresh_profiles.py
chmod 700 ~/.local/bin/gptprof_autoswitch.py

# 3. Добавить quick_commands в config.yaml (см. ниже)

# 4. /restart — чтобы gateway подхватил новые команды
```

### Общие `*prof`-команды во всех профилях

`bin/register_prof_commands.py` собирает уже настроенные quick-команды с именами, оканчивающимися на `prof`, из основного home и `profiles/*/config.yaml`. Затем регистрирует одинаковые определения во всех этих профилях. По умолчанию это только предварительный просмотр:

```bash
python3 bin/register_prof_commands.py --home ~/.hermes
```

Применение через существующий управляемый Hermes CLI:

```bash
python3 bin/register_prof_commands.py --home ~/.hermes --apply --hermes /path/to/managed/hermes
```

Если владелец явно разрешил вызовы во всех допущенных чатах, а не только в ранее закреплённом чате:

```bash
python3 bin/register_prof_commands.py --home ~/.hermes --all-authorized-chats --apply --hermes /path/to/managed/hermes
```

Этот флаг убирает только `allowed_origins` у выбранных quick-команд. Он **не создаёт проверку пользователя**: до применения проверьте штатные admin/user allowlists всех активных транспортов шлюза. Не используйте его в боте, где посторонним разрешён запуск таких команд. По умолчанию привязки чатов сохраняются. Дополнительный `GEMPROF_ALLOWED_ORIGIN`, если он задан внутри команды, также сохраняется; его точное ограничение нужно согласованно изменить отдельно.

Скрипт не копирует auth, ключи, account pools или реестры, не переключает модель, не запускает карточки и не перезапускает шлюз. Несовпадающие определения одной команды требуют ручного согласования, а не молчаливого выбора. Повторный запуск с теми же определениями ничего не пишет. Нативный writer может обновить свой `_config_version`; остальные значения вне выбранных команд проверяются на неизменность. При частичном отказе уже завершённые записи остаются — проверяйте локальные backup-файлы нативного writer, не проигрывайте изменение вслепую.

Передавайте основной `--home`, не home отдельного multiplex-профиля. Шлюзы с горячим чтением quick-команд увидят конфигурацию при следующем вызове; для кеширующей версии используйте её штатную процедуру перезагрузки. Скрипт не угадывает версию и не запускает новый lifecycle owner.

`/opusprof`, `/qwenprof` и другие внешние `*prof`-команды тоже подхватываются, если уже настроены локально. Их probe-модули/skills не входят в этот пакет автоматически. Сохраните явные ссылки на существующего владельца аккаунтов: общая команда не означает общую авторизацию или свежий снимок квоты. Доставка `/gptprof` остаётся в настроенном `GPTPROF_CHAT_ID`, а не автоматически в чате вызова.

### config.yaml (quick_commands)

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

**Важно:** `--global` в обоих алиасах. Без него модель сбрасывается после рестарта gateway.

### Как работает отображение %

```text
5ч остаток  = 100 − used_percent окна до 21600 секунд
нед остаток = 100 − used_percent окна от 518400 секунд
```

Данные берутся из `https://chatgpt.com/backend-api/wham/usage` с кешированием на 15 минут. `primary_window` и `secondary_window` нельзя считать фиксированными именами 5ч/нед: OpenAI меняет их порядок и иногда возвращает только одно окно.

### Autoswitch

```bash
*/5 * * * * /opt/hermes-agent/venv/bin/python3 ~/.local/bin/gptprof_autoswitch.py
```

Скрипт проверяет 5-часовое и недельное окно активного профиля. Он переключает **только OAuth-профиль**, когда доступное окно дошло до `≤5%` остатка или OpenAI вернул явную терминальную OAuth-ошибку (`token_invalidated`, `token_revoked`, `token_expired`). Временные timeout/429/5xx ошибки проверки не считаются исчерпанием лимита и не запускают переключение. Модель/provider не меняются.

Native preference в `codex-account-preference.json` является источником истины: autoswitch синхронизирует его с `auth.json`, поэтому ручной `/gptprof` и фоновая ротация не расходятся.

Для multiplex-профилей, которые должны следовать тому же gptprof-пулу, создайте явный allowlist `~/.hermes/gptprof-autoswitch-profiles.json`:

```json
{"version":1,"profiles":["hermesdev"]}
```

Каждый указанный named profile сохраняет собственный изолированный `auth.json`; autoswitch копирует в него только управляемый Codex-пул и preference, не заимствует root credentials и не трогает другие provider pools. В `profiles/<name>/config.yaml` обязательно:

```yaml
credential_pool_strategies:
  openai-codex: fill_first
```

Если профиль отсутствует, manifest некорректен или стратегия отличается, autoswitch завершается с ошибкой вместо молчаливого использования устаревшего аккаунта.

### Карточки лимитов других провайдеров: `/glmprof`, `/claudeprof`, `/gemprof`

Те же карточки остатка, но для Z.ai GLM Coding Plan и подписки Claude. Только чтение: ничего не переключают и не меняют.

```text
⚡ Z.AI · PRO
🟢 Квота доступна
┈
5 hours:
🟩🟩🟩🟩🟩🟩⬜⬜⬜⬜
Осталось 66%
↻ 27 ноября, 05:37 МСК

Weekly
🟩🟩🟩🟩🟩🟩🟩🟩🟩⬜
Осталось 94%
↻ 3 декабря, 17:33 МСК
┈
🛠 Инструменты · осталось 1000/1000 запросов
🟢 Свежий API · 03:15 МСК
```

Одна клетка — 10% остатка, неполный десяток не закрашивается. Показывается только остаток. Если исчерпан недельный лимит, заголовок 🔴 даже при живом 5-часовом окне. `/claudeprof` показывает отдельным блоком каждый недельный лимит по модели (например, Fable) и у каждого сброса пишет, через сколько он наступит.

| Команда | Источник данных |
|---------|-----------------|
| `/glmprof` | `GET api.z.ai/api/monitor/usage/quota/limit` + `/api/biz/subscription/list`. Ключ: `ZAI_API_KEY` из окружения или из контейнера роутера (`GLMPROF_ZAI_CONTAINER=<имя>`) |
| `/claudeprof` | Локальный probe-модуль `CLAUDEPROF_PROBE=<path.py>` с функцией `fetch()`, которая возвращает объект usage Claude (`limits`: `session`, `weekly_all`, `weekly_scoped`). Заголовок можно задать `CLAUDEPROF_TITLE` |

```yaml
quick_commands:
  glmprof:
    type: exec
    command: GLMPROF_ZAI_CONTAINER=litellm /usr/bin/python3 ~/gptprof-hermes/bin/glmprof.py
    allowed_origins: [telegram:<owner_chat_id>]
  claudeprof:
    type: exec
    command: CLAUDEPROF_PROBE=~/.local/bin/claude_usage_probe.py /usr/bin/python3 ~/gptprof-hermes/bin/claudeprof.py
    allowed_origins: [telegram:<owner_chat_id>]
```

Лимиты — приватные данные: ограничивайте команды своим чатом через `allowed_origins`. Ключи остаются в памяти скрипта и не печатаются. Общий рендер карточек — `bin/quota_card.py`.

#### VClaude: `/vclaudeprof`

`bin/vclaudeprof.py` получает данные через явно настроенный локальный `VCLAUDEPROF_PROBE` (`fetch() -> dict`). Вход и браузер остаются у существующего владельца. Включён read-only helper для уже допущенного браузерного context: проверяет аккаунт до чтения кабинета и закрывает свою вкладку. Никаких паролей, ключей, cookies, профилей браузера или реальных остатков в пакете нет.

Активный остаток и пакеты в очереди показаны отдельно. Это юниты VClaude, не токены и не 5-часовая/недельная квота Claude/Demi. Отсутствие свежих данных не заменяется нулём или чужим провайдером. Для приватного вызова обязателен `VCLAUDEPROF_ALLOWED_ORIGIN`; штатная проверка пользователя шлюзом сохраняется.

Установка, контракт probe и пример quick-команды: [VClaude usage](references/vclaude-usage.md).

Карточка VClaude использует компактное оформление quota-карточек: заголовок `⚡`, статус, разделители `┈`, шкалу из 10 клеток и строку `Осталось N%`. Рядом остаётся точный остаток юнитов; окончание пакета показано датой в МСК и обратным отсчётом. Очередь не прибавляется к доступному остатку. Нет активного пакета, исчерпанный лимит и неизвестный срок отображаются отдельно; пакетные юниты не выдаются за 5h/Weekly или периодический reset.

#### Antigravity: `/gemprof`

`bin/gemprof.py` читает официальный `agy -p /usage --output-format json`: это встроенная команда проверки квот, не запрос к модели. Проверяет `SUCCESS`, `command.name=usage`, ноль ходов и нулевые счётчики токенов; неподтверждённые данные не показывает как доступную квоту. OAuth остаётся внутри существующего CLI. Скрипт не устанавливает CLI, не входит в аккаунт, не переключает модель и не добавляет расписание.

```yaml
quick_commands:
  gemprof:
    type: exec
    command: /usr/bin/python3 ~/gptprof-hermes/bin/gemprof.py
    timeout_seconds: 60
    allowed_origins: [telegram:<owner_chat_id>]
```

Требуются установленный Antigravity CLI с уже настроенным аккаунтом и поддержкой JSON `/usage`, Python 3.10+ и соседний `bin/quota_card.py`. По умолчанию используется `agy` из `PATH`; `GEMPROF_AGY` может задавать один путь к CLI или вашему wrapper, который сохраняет нужные HOME, прокси и ограничения выхода. Это не shell-команда и не место для дополнительных флагов. `GEMPROF_TITLE` задаёт заголовок, `GEMPROF_ALLOWED_ORIGIN=telegram:<owner_chat_id>:<thread_id>` дополнительно ограничивает точную тему до обращения к провайдеру.

Группы Gemini и Claude/GPT не смешиваются; `0%` сохраняется, отсутствующее 5h не выдумывается, epoch 1970 означает неуказанный reset. Истёкшее время сброса не считается подтверждением обновления квоты. `/gemprof` получает свежие данные при каждом вызове без кеша; Telegram ingress проверяется отдельно от локального запуска. Подробнее: [Antigravity quota card](references/antigravity-quota.md).

### Callback (нажатие кнопки профиля)

**Это происходит на уровне Hermes gateway**, а не в `send_buttons.py`.

При нажатии кнопки `gptprof:<slug>:<model>` Hermes gateway (`gateway/platforms/telegram.py`) выполняет:

1. Копирует `access_token` + `refresh_token` из `~/.hermes/gptprof/profiles/<slug>.json` в `auth.json → codex`
2. **Пишет глобальный config**: `model=<model>`, `provider=openai-codex` в `config.yaml` — эквивалент `/model <model> --provider openai-codex --global`
3. Устанавливает session override на уровне gateway
4. evict cached agent → рекомендует `/new` для новой сессии

Таким образом после нажатия кнопки профиля:
- Gateway restart **не сбросит** модель обратно (config.yaml записан)
- Сессия начинает использовать новый профиль сразу

### Настройка профилей

Скилл работает с **локальным пулом профилей** в `$HERMES_HCP`:

```
~/.hermes/gptprof/profiles/
├── profile1.json    ← access_token профиля
├── profile2.json
└── profile3.json
```

Каждый JSON содержит OAuth-токен профиля:

```json
{
  "access_token": "<OAUTH_TOKEN>",
  "expires_at": 1750000000,
  "refresh_token": "<REFRESH_TOKEN>",
  "email": "profile@example.com"
}
```

Активный профиль определяется по `auth.json`:

```json
{
  "codex": {
    "profile": "profile3",
    "access_token": "<ACTIVE_TOKEN>"
  }
}
```

### Локальное обновление OAuth-токенов

`send_buttons.py` сам обновляет access token, если он истекает в ближайшие 48 часов. Для независимости от OpenClaw поставьте локальный timer:

```ini
# /etc/systemd/system/gptprof-token-refresh.service
[Unit]
Description=Refresh Hermes gptprof Codex OAuth tokens
Wants=network-online.target
After=network-online.target

[Service]
Type=oneshot
User=hermes
WorkingDirectory=/home/hermes/gptprof-hermes
Environment=GPTPROF_INTEL64_OPENCLAW_SYNC=0
Environment=GPTPROF_ACCESS_REFRESH_SKEW=172800
ExecStart=/opt/hermes-agent/venv/bin/python3 /home/hermes/gptprof-hermes/bin/refresh_profiles.py
```

```ini
# /etc/systemd/system/gptprof-token-refresh.timer
[Unit]
Description=Run Hermes gptprof Codex OAuth token refresh periodically

[Timer]
OnBootSec=5min
OnUnitActiveSec=6h
RandomizedDelaySec=15min
Persistent=true
Unit=gptprof-token-refresh.service

[Install]
WantedBy=timers.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now gptprof-token-refresh.timer
sudo systemctl start gptprof-token-refresh.service
```

`GPTPROF_INTEL64_OPENCLAW_SYNC=1` оставлен только как break-glass импорт, если локальная копия уже протухла. Нормальный путь — локальный `refresh_profiles.py` + systemd timer.

### Autoswitch (автопереключение)

`codex-profile-manager.py` умеет автоматически переключать профиль, если активный достиг 95% по любому окну:

```bash
python3 ~/.local/bin/codex-profile-manager.py autoswitch
```

Логика: если `active.5h_used >= 95%` ИЛИ `active.weekly_used >= 95%`, и есть простой кандидат с остатком >5% по обоим окнам — переезжаем на него.

### Безопасность

- **Никаких токенов в репозитории** — всё локально
- OAuth client ID — публичные метаданные приложения OpenAI, не секрет
- Smoke-тест проверяет паттерны секретов при пуше

```bash
bash tests/smoke.sh
```

---

## 🇬🇧 English

### What This Is

`gptprof-hermes` is a public Hermes skill wrapping [gptprof-public](https://github.com/evgyur/gptprof-public). It shows a Telegram profile card with inline buttons displaying **remaining %** per profile for the 5-hour and weekly windows.

### Quick Start

```bash
git clone https://github.com/evgyur/gptprof-hermes.git ~/gptprof-hermes
cp bin/codex-profile-manager.py ~/.local/bin/
cp bin/send_buttons.py         ~/.local/bin/
cp bin/refresh_profiles.py     ~/.local/bin/
chmod 700 ~/.local/bin/codex-profile-manager.py
chmod 700 ~/.local/bin/send_buttons.py
chmod 700 ~/.local/bin/refresh_profiles.py
```

Add to `config.yaml` → `quick_commands`:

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

Then `/restart` the gateway to pick up new commands.

### Callback Behavior

Button presses (`gptprof:<slug>:<model>`) are handled by Hermes gateway (`gateway/platforms/telegram.py`). On callback:

1. Copies OAuth tokens from `~/.hermes/gptprof/profiles/<slug>.json` → `auth.json → codex`
2. **Writes global config**: `model=<model>`, `provider=openai-codex` to `config.yaml` (equivalent to `/model <model> --provider openai-codex --global`)
3. Sets session override at gateway level
4. Evicts cached agent → recommends `/new`

This means after pressing a profile button, gateway restarts do **not** reset the model back — the change persists in `config.yaml`.

### How Usage % Is Calculated

```
5h remaining   = 100 − primary_window.used_percent
weekly remain  = 100 − secondary_window.used_percent
```

Fetched from `https://chatgpt.com/backend-api/wham/usage` with 15-minute local cache.

### Security

- **Zero secrets in repo** — all tokens are local
- OAuth client ID is public OpenAI app metadata, not a client secret
- Run `bash tests/smoke.sh` to verify no secrets are committed

### Repository Structure

```
gptprof-hermes/
├── bin/
│   ├── codex-profile-manager.py   # upstream profile manager CLI
│   ├── glmprof.py                 # /glmprof: Z.ai GLM quota card
│   ├── claudeprof.py              # /claudeprof: Claude quota card with per-model limits
│   ├── gemprof.py                 # /gemprof: native Antigravity quota, no model turn
│   ├── quota_card.py              # shared cell-bar card rendering
│   ├── refresh_profiles.py        # local OAuth refresh timer target
│   └── send_buttons.py            # Hermes-native card sender (sends card only)
├── plugin/
│   ├── index.js                   # OpenClaw plugin bridge (stub)
│   ├── openclaw.plugin.json        # Plugin manifest
│   └── package.json
├── references/
│   └── callback-behavior.md        # details on button callback handling
├── tests/
│   ├── smoke.sh                    # syntax + secret-pattern test
│   ├── test_gemprof.py              # Antigravity schema, isolation and collector tests
│   └── test_quota_cards.py         # /glmprof and /claudeprof rendering tests
├── assets/
│   └── gptprof-telegram-status.jpg
├── README.md
└── SKILL.md
```

---

## Команды / Commands

| Команда | Описание |
|---------|----------|
| `/gptprof` | Показать карточку с кнопками и остатком % |
| `/gptt` | Перейти на gpt-5.5 (Codex route), persistent |
| `/mmfast` | Вернуться на MiniMax-M2.7, persistent |
| `/glmprof` | Остаток Z.ai GLM Coding Plan (read-only) |
| `/claudeprof` | Остаток Claude, Fable и другие лимиты по моделям отдельно (read-only) |
| `/gemprof` | Остаток Antigravity по группам Gemini и Claude/GPT (read-only, без генерации) |
| `codex-profile-manager.py status` | CLI: показать статус всех профилей |
| `codex-profile-manager.py autoswitch` | CLI: автопереключение при исчерпании |
| `codex-profile-manager.py switch <slug>` | CLI: переключить на профиль |
| `codex-profile-manager.py refresh` | CLI: обновить cache usage |