#!/usr/bin/env python3
"""Auto-switch Hermes Codex OAuth profile when 5h/week quota is near exhaustion.

Silent on no-op. Prints one compact line only when it switches or when the active
profile is below threshold and no healthy alternative exists.
"""
from __future__ import annotations

import asyncio
import fcntl
import importlib.util
import json
import os
import re
import time
from pathlib import Path
from typing import Any

import aiohttp
import yaml

HERE = Path(__file__).resolve().parent
SEND_BUTTONS = Path(os.getenv("GPTPROF_SEND_BUTTONS", str(HERE / "send_buttons.py")))
AUTH_PATH = Path(os.getenv("HERMES_AUTH", "/home/hermes/.hermes/auth.json"))
THRESHOLD = int(os.getenv("GPTPROF_AUTOSWITCH_THRESHOLD", "5"))
LOCK_PATH = Path(os.getenv("GPTPROF_AUTOSWITCH_LOCK", "/tmp/gptprof-autoswitch.lock"))
AUTH_ERROR_MARKERS = (
    "token_invalidated",
    "token_revoked",
    "token_expired",
    "invalid_token",
    "unauthorized",
)
STATE_PATH = Path(os.getenv("GPTPROF_AUTOSWITCH_STATE", "/tmp/gptprof_autoswitch_state.json"))
PREFERENCE_PATH = Path(
    os.getenv("GPTPROF_CODEX_PREFERENCE", str(AUTH_PATH.parent / "codex-account-preference.json"))
)
MIRROR_MANIFEST_PATH = Path(
    os.getenv(
        "GPTPROF_AUTOSWITCH_MIRRORS",
        str(AUTH_PATH.parent / "gptprof-autoswitch-profiles.json"),
    )
)
_PROFILE_SLUG = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")

spec = importlib.util.spec_from_file_location("gptprof_send_buttons", SEND_BUTTONS)
if spec is None or spec.loader is None:
    raise SystemExit(f"cannot load {SEND_BUTTONS}")
gptprof = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gptprof)  # type: ignore[union-attr]


def pct(value: Any) -> int | None:
    return value if isinstance(value, int) else None


def usage_error(usage: dict[str, Any]) -> str | None:
    value = str(usage.get("usage_error") or "").strip()
    return value or None


def is_terminal_auth_error(usage: dict[str, Any]) -> bool:
    error = (usage_error(usage) or "").lower()
    return bool(error) and any(marker in error for marker in AUTH_ERROR_MARKERS)


def score(usage: dict[str, Any]) -> int:
    p = pct(usage.get("primary_left"))
    s = pct(usage.get("secondary_left"))
    if usage_error(usage):
        return -1
    available = [value for value in (p, s) if value is not None]
    return min(available) if available else -1


def should_switch(usage: dict[str, Any]) -> bool:
    p = pct(usage.get("primary_left"))
    s = pct(usage.get("secondary_left"))
    if usage_error(usage):
        # A transient usage probe failure is not quota exhaustion. Only an
        # explicit terminal OAuth error may trigger profile failover.
        return is_terminal_auth_error(usage)
    return (p is not None and p <= THRESHOLD) or (s is not None and s <= THRESHOLD)


def load_state() -> dict[str, Any]:
    try:
        return json.loads(STATE_PATH.read_text())
    except Exception:
        return {}


def save_state(state: dict[str, Any]) -> None:
    tmp = STATE_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n")
    tmp.replace(STATE_PATH)


def native_preference_slug(
    profiles: dict[str, dict[str, Any]],
    *,
    auth_path: Path | None = None,
    preference_path: Path | None = None,
) -> str | None:
    target_auth_path = Path(auth_path or AUTH_PATH)
    target_preference_path = Path(preference_path or PREFERENCE_PATH)
    try:
        if target_preference_path.is_symlink() or not target_preference_path.is_file():
            return None
        preference = json.loads(target_preference_path.read_text(encoding="utf-8"))
        entry_id = preference.get("entry_id") if preference.get("version") == 1 else None
        auth = gptprof.load_json(str(target_auth_path), {})
        rows = (auth.get("credential_pool") or {}).get("openai-codex") or []
        matches = [row for row in rows if isinstance(row, dict) and row.get("id") == entry_id]
        if len(matches) != 1:
            return None
        slug = matches[0].get("profile") or matches[0].get("label")
        profile = profiles.get(slug) if isinstance(slug, str) else None
        return slug if isinstance(profile, dict) and profile.get("access_token") else None
    except (OSError, ValueError, AttributeError, TypeError):
        return None


def set_native_preference(
    slug: str,
    *,
    auth_path: Path | None = None,
    preference_path: Path | None = None,
) -> None:
    target_auth_path = Path(auth_path or AUTH_PATH)
    target_preference_path = Path(preference_path or PREFERENCE_PATH)
    auth = gptprof.load_json(str(target_auth_path), {})
    rows = (auth.get("credential_pool") or {}).get("openai-codex") or []
    matches = [
        row for row in rows
        if isinstance(row, dict)
        and (row.get("profile") == slug or row.get("label") == slug)
        and isinstance(row.get("id"), str)
        and row.get("id")
    ]
    if len(matches) != 1:
        raise RuntimeError(f"native Codex pool has no unique gptprof entry for {slug!r}")
    payload = {"version": 1, "entry_id": matches[0]["id"]}
    try:
        if (
            not target_preference_path.is_symlink()
            and json.loads(target_preference_path.read_text(encoding="utf-8")) == payload
        ):
            return
    except (OSError, ValueError, AttributeError):
        pass
    if target_preference_path.is_symlink():
        raise RuntimeError("refusing to replace symlinked Codex preference")
    target_preference_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = target_preference_path.with_name(f".{target_preference_path.name}.{os.getpid()}.tmp")
    data = (json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, target_preference_path)
        os.chmod(target_preference_path, 0o600)
        directory_fd = os.open(
            target_preference_path.parent,
            os.O_RDONLY | getattr(os, "O_DIRECTORY", 0),
        )
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        try:
            tmp.unlink()
        except FileNotFoundError:
            pass
    if native_preference_slug(
        gptprof.load_profiles(),
        auth_path=target_auth_path,
        preference_path=target_preference_path,
    ) != slug:
        raise RuntimeError(f"native Codex preference verification failed for {slug!r}")


def mirror_profile_homes() -> list[Path]:
    if not MIRROR_MANIFEST_PATH.exists():
        return []
    if MIRROR_MANIFEST_PATH.is_symlink():
        raise RuntimeError("refusing symlinked gptprof mirror manifest")
    data = json.loads(MIRROR_MANIFEST_PATH.read_text(encoding="utf-8"))
    names = data.get("profiles") if isinstance(data, dict) and data.get("version") == 1 else None
    if not isinstance(names, list) or not names:
        raise RuntimeError("invalid gptprof mirror manifest")
    homes = []
    for name in names:
        if not isinstance(name, str) or not _PROFILE_SLUG.fullmatch(name):
            raise RuntimeError("invalid gptprof mirror profile")
        home = AUTH_PATH.parent / "profiles" / name
        if home.is_symlink() or not home.is_dir():
            raise RuntimeError(f"missing gptprof mirror profile: {name}")
        config_path = home / "config.yaml"
        config = yaml.safe_load(config_path.read_text(encoding="utf-8")) if config_path.is_file() else None
        strategy = ((config or {}).get("credential_pool_strategies") or {}).get("openai-codex")
        if strategy != "fill_first":
            raise RuntimeError(f"gptprof mirror profile {name} must use fill_first")
        homes.append(home)
    return homes


def sync_profile_mirrors(
    slug: str,
    profiles: dict[str, dict[str, Any]],
    *,
    reset_active_status: bool,
) -> None:
    for home in mirror_profile_homes():
        auth_path = home / "auth.json"
        selected = gptprof.sync_all_profiles_to_auth(
            active_slug=slug,
            profiles=profiles,
            reset_active_status=reset_active_status,
            auth_path=auth_path,
        )
        if selected != slug:
            raise RuntimeError(f"failed to synchronize gptprof mirror: {home.name}")
        set_native_preference(
            slug,
            auth_path=auth_path,
            preference_path=home / "codex-account-preference.json",
        )


def profile_catalog(profiles: dict[str, dict[str, Any]]) -> list[tuple[str, str, str]]:
    if hasattr(gptprof, "profile_catalog"):
        return gptprof.profile_catalog(profiles)
    seen: set[str] = set()
    items: list[tuple[str, str, str]] = []
    for slug, plan, model in getattr(gptprof, "PROFILES", []):
        items.append((slug, plan, model))
        seen.add(slug)
    for slug in sorted(profiles):
        if slug not in seen:
            items.append((slug, str(profiles[slug].get("plan") or "OpenAI"), "gpt-5.5"))
    return items


def switch_profile_auth(slug: str, profiles: dict[str, dict[str, Any]]) -> None:
    """Switch auth only; do not change model/provider route."""
    selected = gptprof.sync_all_profiles_to_auth(
        active_slug=slug,
        profiles=profiles,
        reset_active_status=True,
        auth_path=AUTH_PATH,
    )
    if selected != slug:
        raise RuntimeError(f"gptprof pool reconciliation selected {selected!r}, expected {slug!r}")
    set_native_preference(slug)
    sync_profile_mirrors(slug, profiles, reset_active_status=True)


async def collect_usage(profiles: dict[str, dict[str, Any]], catalog: list[tuple[str, str, str]]) -> dict[str, dict[str, Any]]:
    cache = gptprof.load_cache()
    connector = aiohttp.TCPConnector(limit=6, force_close=True)
    async with aiohttp.ClientSession(connector=connector) as session:
        for slug, _plan, _model in catalog:
            profile = profiles.get(slug) or {}
            if profile.get("access_token"):
                refreshed, err = await gptprof.refresh_profile_token(session, slug, profile)
                if refreshed:
                    profiles[slug] = profile
                    cache.pop(slug, None)
                elif err:
                    profile["_refresh_error"] = err
        tasks = []
        for slug, _plan, _model in catalog:
            token = str((profiles.get(slug) or {}).get("access_token") or "")
            if token:
                tasks.append(gptprof.fetch_usage(session, token, slug, cache))
        results = await asyncio.gather(*tasks) if tasks else []
    gptprof.save_cache(cache)
    return {slug: usage for slug, usage in results}


async def main() -> int:
    LOCK_PATH.touch(exist_ok=True)
    with LOCK_PATH.open("r+") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return 0

        profiles = gptprof.load_profiles()
        catalog = profile_catalog(profiles)
        current = (
            native_preference_slug(profiles)
            or gptprof.get_current_profile()
            or (catalog[0][0] if catalog else None)
        )
        if not current:
            print("gptprof-autoswitch: no current profile")
            return 1

        usage_map = await collect_usage(profiles, catalog)
        current_usage = usage_map.get(current, {})
        if not should_switch(current_usage):
            selected = gptprof.sync_all_profiles_to_auth(
                active_slug=current,
                profiles=profiles,
                auth_path=AUTH_PATH,
            )
            if selected != current:
                raise RuntimeError(
                    f"gptprof pool reconciliation selected {selected!r}, expected {current!r}"
                )
            set_native_preference(current)
            sync_profile_mirrors(current, profiles, reset_active_status=False)
            return 0

        candidates = []
        for slug, _plan, _model in catalog:
            if slug == current:
                continue
            profile = profiles.get(slug) or {}
            if not profile.get("access_token"):
                continue
            sc = score(usage_map.get(slug, {}))
            if sc > THRESHOLD:
                candidates.append((sc, slug, profile))
        candidates.sort(reverse=True, key=lambda x: x[0])

        state = load_state()
        now = time.time()
        if not candidates:
            if now - float(state.get("last_no_candidate_at") or 0) > 3600:
                state["last_no_candidate_at"] = now
                state["last_no_candidate_usage"] = current_usage
                save_state(state)
                err = usage_error(current_usage)
                if err:
                    reason = f"terminal auth error={err}"
                else:
                    reason = (
                        f"quota low (5h={current_usage.get('primary_left')}%, "
                        f"week={current_usage.get('secondary_left')}%)"
                    )
                print(
                    f"⚠️ gptprof autoswitch: {current} {reason}; "
                    f"no alternative profile above {THRESHOLD}%."
                )
            return 0

        best_score, target, _target_profile = candidates[0]
        switch_profile_auth(target, profiles)
        state.update({
            "last_switch_at": now,
            "from": current,
            "to": target,
            "target_score": best_score,
            "threshold": THRESHOLD,
            "current_usage": current_usage,
            "target_usage": usage_map.get(target, {}),
        })
        save_state(state)
        tgt = usage_map.get(target, {})
        print(
            f"🔁 gptprof autoswitch: {current} → {target}; "
            f"old 5h={current_usage.get('primary_left')}% week={current_usage.get('secondary_left')}%; "
            f"new 5h={tgt.get('primary_left')}% week={tgt.get('secondary_left')}%; "
            "model unchanged"
        )
        return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
