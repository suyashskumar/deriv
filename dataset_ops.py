from __future__ import annotations

import hashlib
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from typing import Any


TARGET_MIN_USERS = 8
TARGET_MIN_TRADES = 800

DEFAULT_STAKE_BY_PROFILE = {
    "martingale": 5.0,
    "anti_martingale": 5.0,
    "revenge_trading": 10.0,
    "news_chasing": 20.0,
    "scalper": 1.0,
    "position_doubling": 5.0,
    "normal": 10.0,
    "balanced": 10.0,
}


def parse_iso8601(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def iso_z(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def stable_int(seed_text: str) -> int:
    return int(hashlib.sha256(seed_text.encode("utf-8")).hexdigest()[:16], 16)


def stable_choice(seq, seed_text: str):
    return seq[stable_int(seed_text) % len(seq)]


def safe_num(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except Exception:
        return default


def normalize_trade(trade: dict[str, Any]) -> dict[str, Any]:
    t = deepcopy(trade)
    t["user_id"] = str(t["user_id"])
    t["trade_id"] = str(t["trade_id"])
    t["open_ts"] = str(t["open_ts"])
    t["close_ts"] = str(t["close_ts"])
    t["instrument"] = str(t.get("instrument", "Synthetic Asset"))
    t["direction"] = str(t.get("direction", "rise"))
    t["stake_usd"] = round(safe_num(t.get("stake_usd", 0.0)), 2)
    t["payout_usd"] = round(safe_num(t.get("payout_usd", 0.0)), 2)
    t["result"] = str(t.get("result", "loss"))
    t["session_id"] = str(t.get("session_id", "s_0000"))
    return t


def _canonical_user_id(index: int) -> str:
    return f"u_{index:03d}"


def _ensure_user_universe(existing_users: list[str], min_users: int = TARGET_MIN_USERS) -> list[str]:
    users = sorted({str(u) for u in existing_users})
    numeric_existing = set()
    for u in users:
        if u.startswith("u_") and u[2:].isdigit():
            numeric_existing.add(int(u[2:]))

    next_idx = 1
    while len(users) < min_users:
        while next_idx in numeric_existing:
            next_idx += 1
        candidate = _canonical_user_id(next_idx)
        if candidate not in users:
            users.append(candidate)
            numeric_existing.add(next_idx)
        next_idx += 1

    return sorted(users)


def _profile_for_user(user_id: str, position: int) -> str:
    if user_id == "u_001":
        return "martingale"
    profiles = [
        "martingale",
        "anti_martingale",
        "news_chasing",
        "scalper",
        "revenge_trading",
        "position_doubling",
        "normal",
        "balanced",
    ]
    return profiles[position % len(profiles)]


def _session_for(user_id: str, trade_idx: int) -> str:
    return f"s_{stable_int(f'{user_id}:{trade_idx}:session') % 9000 + 1000}"


def _result_for(profile: str, user_id: str, trade_idx: int) -> str:
    score = stable_int(f"{profile}:{user_id}:{trade_idx}:result")
    if profile in {"martingale", "revenge_trading", "position_doubling"}:
        return "loss" if score % 100 < 62 else "win"
    if profile == "anti_martingale":
        return "win" if score % 100 < 62 else "loss"
    if profile == "news_chasing":
        return "loss" if score % 100 < 58 else "win"
    if profile == "scalper":
        return "win" if score % 100 < 52 else "loss"
    return "win" if score % 100 < 50 else "loss"


def _stake_for(profile: str, prev_stake: float, prev_result: str | None, user_id: str, trade_idx: int) -> float:
    base = DEFAULT_STAKE_BY_PROFILE.get(profile, 10.0)
    jitter = 0.85 + (stable_int(f"{user_id}:{trade_idx}:stake") % 31) / 100.0  # 0.85..1.15

    if profile == "martingale":
        if prev_result == "loss":
            return round(max(1.0, prev_stake * 2.0), 2)
        return round(base * jitter, 2)

    if profile == "position_doubling":
        if prev_result == "loss":
            return round(max(1.0, prev_stake * 2.0), 2)
        return round(base * jitter, 2)

    if profile == "anti_martingale":
        if prev_result == "win":
            return round(max(1.0, prev_stake * 1.5), 2)
        return round(base * jitter, 2)

    if profile == "revenge_trading":
        if prev_result == "loss":
            return round(max(1.0, prev_stake * (1.15 + (trade_idx % 3) * 0.1)), 2)
        return round(base * (0.9 + (trade_idx % 5) * 0.05), 2)

    if profile == "news_chasing":
        if trade_idx % 6 in {0, 1}:
            return round(base * 2.5 * jitter, 2)
        return round(base * jitter, 2)

    if profile == "scalper":
        return round(max(0.5, 1.0 + (trade_idx % 4) * 0.5), 2)

    if profile == "balanced":
        return round(base * (0.95 + (trade_idx % 7) * 0.03), 2)

    return round(base * jitter, 2)


def _next_delta(profile: str, trade_idx: int, prev_result: str | None, user_id: str) -> timedelta:
    seed = stable_int(f"{profile}:{user_id}:{trade_idx}:delta")
    if profile == "scalper":
        secs = 18 + seed % 45
    elif profile == "revenge_trading":
        secs = 22 + seed % 60 if prev_result == "loss" else 90 + seed % 120
    elif profile == "news_chasing":
        secs = 15 + seed % 80
    elif profile == "martingale":
        secs = 35 + seed % 180
    elif profile == "anti_martingale":
        secs = 60 + seed % 240
    elif profile == "position_doubling":
        secs = 30 + seed % 150
    else:
        secs = 45 + seed % 210
    return timedelta(seconds=secs)


def _calendar_anchor(calendar_events: list[dict[str, Any]]) -> datetime:
    high = [e for e in calendar_events if str(e.get("impact", "")).lower() == "high"]
    source = high[0] if high else (calendar_events[0] if calendar_events else None)
    if source:
        return parse_iso8601(str(source["datetime_utc"]))
    return datetime(2025, 8, 1, 13, 30, tzinfo=timezone.utc)


def _make_trade_id(counter: int) -> str:
    return f"t_{counter:05d}"


def _make_synthetic_trade(
    user_id: str,
    profile: str,
    trade_idx: int,
    open_ts: datetime,
    close_delta: timedelta,
    prev_stake: float,
    prev_result: str | None,
    global_counter: int,
    session_id: str | None = None,
) -> dict[str, Any]:
    result = _result_for(profile, user_id, trade_idx)
    stake = _stake_for(profile, prev_stake, prev_result, user_id, trade_idx)
    payout = round(stake * (1.92 if result == "win" else 0.0), 2)

    instrument_choices = [
        "Volatility 75 Index",
        "EURUSD",
        "GBPUSD",
        "USDJPY",
        "NASDAQ 100",
        "S&P 500",
    ]
    instrument = stable_choice(instrument_choices, f"{user_id}:{profile}:{trade_idx}:instrument")
    direction = stable_choice(["rise", "fall"], f"{user_id}:{profile}:{trade_idx}:direction")
    sess = session_id or _session_for(user_id, trade_idx)

    close_ts = open_ts + close_delta
    return {
        "user_id": user_id,
        "trade_id": _make_trade_id(global_counter),
        "open_ts": iso_z(open_ts),
        "close_ts": iso_z(close_ts),
        "instrument": instrument,
        "direction": direction,
        "stake_usd": stake,
        "payout_usd": payout,
        "result": result,
        "session_id": sess,
    }


def extend_or_validate_dataset(
    trades_payload: dict[str, Any],
    economic_calendar: list[dict[str, Any]],
    min_users: int = TARGET_MIN_USERS,
    min_trades: int = TARGET_MIN_TRADES,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if "trades" not in trades_payload or not isinstance(trades_payload["trades"], list):
        raise ValueError("trades payload must contain a list under 'trades'")

    original_trades = [normalize_trade(t) for t in trades_payload["trades"]]
    original_trades.sort(key=lambda t: (t["open_ts"], t["trade_id"]))
    original_users = sorted({t["user_id"] for t in original_trades})

    users = _ensure_user_universe(original_users, min_users=min_users)
    existing_by_user: dict[str, list[dict[str, Any]]] = {u: [] for u in users}
    for trade in original_trades:
        existing_by_user.setdefault(trade["user_id"], []).append(trade)

    current_total = len(original_trades)
    target_total = max(min_trades, current_total)

    if current_total >= min_trades and len(users) >= min_users:
        summary = {
            "extended": False,
            "original_trade_count": current_total,
            "final_trade_count": current_total,
            "original_user_count": len(original_users),
            "final_user_count": len(users),
            "synthetic_trade_count": 0,
            "added_users": [u for u in users if u not in original_users],
        }
        return original_trades, summary

    n_users = len(users)
    base_quota = target_total // n_users
    remainder = target_total % n_users
    quotas = {u: base_quota + (1 if i < remainder else 0) for i, u in enumerate(users)}

    calendar_anchor = _calendar_anchor(economic_calendar)
    synthetic: list[dict[str, Any]] = []
    global_counter = len(original_trades) + 1

    user_state: dict[str, dict[str, Any]] = {}
    for i, user_id in enumerate(users):
        profile = _profile_for_user(user_id, i)
        user_trades = existing_by_user.get(user_id, [])
        if user_trades:
            last_trade = user_trades[-1]
            last_open = parse_iso8601(last_trade["open_ts"])
            last_stake = float(last_trade["stake_usd"])
            last_result = str(last_trade["result"])
        else:
            last_trade = None
            last_open = calendar_anchor - timedelta(minutes=30 + i * 15)
            last_stake = DEFAULT_STAKE_BY_PROFILE.get(profile, 10.0)
            last_result = None

        user_state[user_id] = {
            "profile": profile,
            "last_open": last_open,
            "last_stake": last_stake,
            "last_result": last_result,
            "next_trade_idx": len(user_trades) + 1,
            "session_id": last_trade["session_id"] if last_trade else _session_for(user_id, 0),
        }

    for user_id in users:
        need = max(0, quotas[user_id] - len(existing_by_user.get(user_id, [])))
        state = user_state[user_id]
        for _ in range(need):
            profile = state["profile"]
            trade_idx = state["next_trade_idx"]

            if profile == "news_chasing":
                anchor = calendar_anchor + timedelta(seconds=stable_int(f"{user_id}:{trade_idx}:news_anchor") % 180 - 90)
                open_ts = anchor + timedelta(seconds=stable_int(f"{user_id}:{trade_idx}:news_open") % 240 - 120)
                close_delta = timedelta(seconds=20 + stable_int(f"{user_id}:{trade_idx}:news_close") % 45)
            else:
                open_ts = state["last_open"] + _next_delta(profile, trade_idx, state["last_result"], user_id)
                close_delta = timedelta(seconds=20 + stable_int(f"{user_id}:{trade_idx}:close") % 90)

            trade = _make_synthetic_trade(
                user_id=user_id,
                profile=profile,
                trade_idx=trade_idx,
                open_ts=open_ts,
                close_delta=close_delta,
                prev_stake=state["last_stake"],
                prev_result=state["last_result"],
                global_counter=global_counter,
                session_id=state["session_id"] if trade_idx % 10 else _session_for(user_id, trade_idx),
            )
            synthetic.append(trade)

            state["last_open"] = parse_iso8601(trade["open_ts"])
            state["last_stake"] = float(trade["stake_usd"])
            state["last_result"] = str(trade["result"])
            state["next_trade_idx"] += 1
            global_counter += 1

    merged = original_trades + synthetic
    merged.sort(key=lambda t: (t["open_ts"], t["trade_id"]))

    summary = {
        "extended": True,
        "original_trade_count": current_total,
        "final_trade_count": len(merged),
        "original_user_count": len(original_users),
        "final_user_count": len({t["user_id"] for t in merged}),
        "synthetic_trade_count": len(synthetic),
        "added_users": [u for u in users if u not in original_users],
        "target_total": target_total,
        "target_users": len(users),
        "user_profiles": {u: user_state[u]["profile"] for u in users},
        "quotas": quotas,
    }

    return merged, summary