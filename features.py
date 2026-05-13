from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import fmean
from typing import Any


HIGH_IMPACT_WINDOW_SECONDS = 300  # 5 minutes


def parse_iso8601(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def iso_z(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def safe_mean(values: list[float]) -> float:
    return round(fmean(values), 6) if values else 0.0


def safe_ratio(numerator: float, denominator: float) -> float:
    if denominator == 0:
        return 0.0
    return round(numerator / denominator, 6)


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _trade_sort_key(trade: dict[str, Any]) -> tuple[str, str]:
    return (str(trade["open_ts"]), str(trade["trade_id"]))


def _calendar_sort_key(event: dict[str, Any]) -> str:
    return str(event["datetime_utc"])


def _high_impact_events(economic_calendar: list[dict[str, Any]]) -> list[dict[str, Any]]:
    events = [
        event
        for event in economic_calendar
        if str(event.get("impact", "")).lower() == "high"
    ]
    return sorted(events, key=_calendar_sort_key)


def _closest_high_impact_delta_seconds(
    trade_open: datetime,
    high_events: list[dict[str, Any]],
) -> tuple[float | None, dict[str, Any] | None]:
    best_delta: float | None = None
    best_event: dict[str, Any] | None = None

    for event in high_events:
        event_dt = parse_iso8601(str(event["datetime_utc"]))
        delta = abs((trade_open - event_dt).total_seconds())
        if delta <= HIGH_IMPACT_WINDOW_SECONDS and (best_delta is None or delta < best_delta):
            best_delta = delta
            best_event = event

    return best_delta, best_event


def compute_user_features(
    user_id: str,
    trades: list[dict[str, Any]],
    economic_calendar: list[dict[str, Any]],
) -> dict[str, Any]:
    user_trades = sorted(
        [trade for trade in trades if str(trade["user_id"]) == user_id],
        key=_trade_sort_key,
    )
    if not user_trades:
        raise ValueError(f"No trades found for user_id={user_id}")

    high_events = _high_impact_events(economic_calendar)

    stakes = [float(t["stake_usd"]) for t in user_trades]
    payouts = [float(t["payout_usd"]) for t in user_trades]
    results = [str(t["result"]) for t in user_trades]

    open_times = [parse_iso8601(str(t["open_ts"])) for t in user_trades]
    close_times = [parse_iso8601(str(t["close_ts"])) for t in user_trades]

    total_trades = len(user_trades)
    wins = sum(1 for r in results if r == "win")
    losses = sum(1 for r in results if r == "loss")

    # Average stake
    average_stake_usd = safe_mean(stakes)

    # Win rate
    win_rate = safe_ratio(wins, total_trades)

    # Net P/L
    total_net_profit_loss_usd = round(sum(payouts[i] - stakes[i] for i in range(total_trades)), 6)

    # Trades per minute: total trades / active span minutes
    active_span_seconds = max(1.0, (max(close_times) - min(open_times)).total_seconds())
    trades_per_minute = round(total_trades / (active_span_seconds / 60.0), 6)

    # High-impact news proximity
    news_matches: list[dict[str, Any]] = []
    news_match_count = 0
    for trade in user_trades:
        trade_open = parse_iso8601(str(trade["open_ts"]))
        delta, matched_event = _closest_high_impact_delta_seconds(trade_open, high_events)
        if delta is not None and matched_event is not None:
            news_match_count += 1
            news_matches.append(
                {
                    "trade_id": str(trade["trade_id"]),
                    "trade_open_ts": str(trade["open_ts"]),
                    "event": str(matched_event["event"]),
                    "event_datetime_utc": str(matched_event["datetime_utc"]),
                    "delta_seconds": round(delta, 6),
                }
            )

    trades_within_5m_high_impact_news_pct = safe_ratio(news_match_count, total_trades)

    # Stake escalation after losses
    loss_followups: list[dict[str, Any]] = []
    escalation_ratios: list[float] = []
    for prev_trade, next_trade in zip(user_trades, user_trades[1:]):
        if str(prev_trade["result"]) == "loss":
            prev_stake = float(prev_trade["stake_usd"])
            next_stake = float(next_trade["stake_usd"])
            ratio = safe_ratio(next_stake, prev_stake)
            escalation_ratios.append(ratio)
            loss_followups.append(
                {
                    "prev_trade_id": str(prev_trade["trade_id"]),
                    "next_trade_id": str(next_trade["trade_id"]),
                    "prev_result": str(prev_trade["result"]),
                    "prev_stake_usd": round(prev_stake, 6),
                    "next_stake_usd": round(next_stake, 6),
                    "stake_ratio": ratio,
                }
            )

    stake_escalation_ratio_after_losses = safe_mean(escalation_ratios)

    # Revenge interval: time between a losing trade and the next trade
    revenge_intervals: list[float] = []
    revenge_pairs: list[dict[str, Any]] = []
    for prev_trade, next_trade in zip(user_trades, user_trades[1:]):
        if str(prev_trade["result"]) == "loss":
            prev_close = parse_iso8601(str(prev_trade["close_ts"]))
            next_open = parse_iso8601(str(next_trade["open_ts"]))
            interval_seconds = max(0.0, (next_open - prev_close).total_seconds())
            revenge_intervals.append(interval_seconds)
            revenge_pairs.append(
                {
                    "prev_trade_id": str(prev_trade["trade_id"]),
                    "next_trade_id": str(next_trade["trade_id"]),
                    "prev_close_ts": str(prev_trade["close_ts"]),
                    "next_open_ts": str(next_trade["open_ts"]),
                    "interval_seconds": round(interval_seconds, 6),
                }
            )

    revenge_interval_seconds = safe_mean(revenge_intervals)

    # Longest losing streak
    longest_losing_streak = 0
    current_streak = 0
    for result in results:
        if result == "loss":
            current_streak += 1
            longest_losing_streak = max(longest_losing_streak, current_streak)
        else:
            current_streak = 0

    # Average session duration
    sessions: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for trade in user_trades:
        sessions[str(trade["session_id"])].append(trade)

    session_durations: list[dict[str, Any]] = []
    duration_values_seconds: list[float] = []
    for session_id, session_trades in sessions.items():
        session_opens = [parse_iso8601(str(t["open_ts"])) for t in session_trades]
        session_closes = [parse_iso8601(str(t["close_ts"])) for t in session_trades]
        duration_seconds = max(0.0, (max(session_closes) - min(session_opens)).total_seconds())
        duration_values_seconds.append(duration_seconds)
        session_durations.append(
            {
                "session_id": session_id,
                "trade_count": len(session_trades),
                "duration_seconds": round(duration_seconds, 6),
                "first_open_ts": str(min(session_opens).astimezone(timezone.utc).isoformat().replace("+00:00", "Z")),
                "last_close_ts": str(max(session_closes).astimezone(timezone.utc).isoformat().replace("+00:00", "Z")),
                "trade_ids": [str(t["trade_id"]) for t in sorted(session_trades, key=_trade_sort_key)],
            }
        )

    average_session_duration_seconds = safe_mean(duration_values_seconds)

    feature_values = {
        "average_stake_usd": average_stake_usd,
        "stake_escalation_ratio_after_losses": stake_escalation_ratio_after_losses,
        "trades_per_minute": trades_per_minute,
        "trades_within_5min_high_impact_news_pct": trades_within_5m_high_impact_news_pct,
        "win_rate": win_rate,
        "revenge_interval_seconds": revenge_interval_seconds,
        "longest_losing_streak": int(longest_losing_streak),
        "total_trades": int(total_trades),
        "total_net_profit_loss_usd": total_net_profit_loss_usd,
        "average_session_duration_seconds": average_session_duration_seconds,
    }

    source_support = {
        "trade_ids": [str(t["trade_id"]) for t in user_trades],
        "total_trades": total_trades,
        "wins": wins,
        "losses": losses,
        "high_impact_events_considered": len(high_events),
        "news_matches_count": news_match_count,
        "loss_followup_pairs_count": len(loss_followups),
        "revenge_pair_count": len(revenge_pairs),
        "session_count": len(sessions),
    }

    return {
        "user_id": user_id,
        "stage": "FEATURES_COMPUTED",
        "computed_at": iso_z(datetime.now(timezone.utc)),
        "feature_values": feature_values,
        "source_support": source_support,
        "supporting_sequences": {
            "news_matches": news_matches,
            "loss_followups": loss_followups,
            "revenge_pairs": revenge_pairs,
            "session_durations": session_durations,
        },
    }


def compute_and_write_all_user_features(
    trades: list[dict[str, Any]],
    economic_calendar: list[dict[str, Any]],
    output_dir: Path,
) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)

    user_ids = sorted({str(trade["user_id"]) for trade in trades})
    written_files: list[str] = []
    per_user_summary: dict[str, Any] = {}

    for user_id in user_ids:
        payload = compute_user_features(user_id, trades, economic_calendar)
        path = output_dir / f"{user_id}.json"
        write_json(path, payload)
        written_files.append(str(path))
        per_user_summary[user_id] = {
            "feature_file": str(path),
            "total_trades": payload["feature_values"]["total_trades"],
            "longest_losing_streak": payload["feature_values"]["longest_losing_streak"],
            "win_rate": payload["feature_values"]["win_rate"],
        }

    return {
        "feature_files_written": written_files,
        "user_count": len(user_ids),
        "per_user_summary": per_user_summary,
    }