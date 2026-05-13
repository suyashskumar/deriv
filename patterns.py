from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from llm_logger import log_llm_call

ALLOWED_PATTERNS = [
    "martingale",
    "anti_martingale",
    "revenge_trading",
    "news_chasing",
    "scalping",
    "position_doubling",
    "normal",
    "insufficient_evidence",
]

PATTERN_DEFINITIONS = {
    "martingale": "Stakes increase after losses to recover prior losses.",
    "anti_martingale": "Stakes increase after wins, decreasing after losses.",
    "revenge_trading": "Rapid re-entry after losses with shorter intervals.",
    "news_chasing": "Trades cluster around high-impact news windows.",
    "scalping": "High trade frequency and short sessions.",
    "position_doubling": "Explicit doubling behavior after losses regardless of outcome.",
    "normal": "No dominant risky pattern detected.",
    "insufficient_evidence": "Not enough trades or signals to classify.",
}


def _trade_sort_key(trade: dict[str, Any]) -> tuple[str, str]:
    return (str(trade["open_ts"]), str(trade["trade_id"]))


def _compact_trade(trade: dict[str, Any]) -> dict[str, Any]:
    return {
        "trade_id": str(trade["trade_id"]),
        "open_ts": str(trade["open_ts"]),
        "close_ts": str(trade["close_ts"]),
        "stake_usd": float(trade["stake_usd"]),
        "payout_usd": float(trade["payout_usd"]),
        "result": str(trade["result"]),
        "session_id": str(trade["session_id"]),
        "instrument": str(trade.get("instrument", "")),
        "direction": str(trade.get("direction", "")),
    }


def _build_prompt(user_id: str, feature_payload: dict[str, Any], last_trades: list[dict[str, Any]]) -> str:
    feature_values = feature_payload["feature_values"]
    definitions = "\n".join([f"- {k}: {v}" for k, v in PATTERN_DEFINITIONS.items()])
    return (
        "You are classifying trading behavior. Use only the allowed vocabulary.\n\n"
        f"User: {user_id}\n"
        f"Allowed patterns: {', '.join(ALLOWED_PATTERNS)}\n"
        f"Definitions:\n{definitions}\n\n"
        f"Features: {json.dumps(feature_values, sort_keys=True)}\n"
        f"Last 30 trades: {json.dumps(last_trades, sort_keys=True)}\n\n"
        "Return JSON with user_id, patterns, evidence, confidence."
    )


def _loss_followup_trade_ids(feature_payload: dict[str, Any], limit: int = 3) -> list[str]:
    followups = feature_payload.get("supporting_sequences", {}).get("loss_followups", [])
    trade_ids: list[str] = []
    for entry in followups:
        trade_ids.append(str(entry.get("prev_trade_id")))
        trade_ids.append(str(entry.get("next_trade_id")))
        if len(trade_ids) >= limit:
            break
    return [tid for tid in trade_ids if tid][:limit]


def _news_trade_ids(feature_payload: dict[str, Any], limit: int = 3) -> list[str]:
    matches = feature_payload.get("supporting_sequences", {}).get("news_matches", [])
    trade_ids = [str(match.get("trade_id")) for match in matches if match.get("trade_id")]
    return trade_ids[:limit]


def _revenge_trade_ids(feature_payload: dict[str, Any], limit: int = 3) -> list[str]:
    pairs = feature_payload.get("supporting_sequences", {}).get("revenge_pairs", [])
    trade_ids: list[str] = []
    for entry in pairs:
        trade_ids.append(str(entry.get("prev_trade_id")))
        trade_ids.append(str(entry.get("next_trade_id")))
        if len(trade_ids) >= limit:
            break
    return [tid for tid in trade_ids if tid][:limit]


def _pick_recent_trade_ids(trades: list[dict[str, Any]], limit: int = 3) -> list[str]:
    return [str(t["trade_id"]) for t in trades[-limit:]] if trades else []


def _mock_classify(
    user_id: str,
    feature_payload: dict[str, Any],
    last_trades: list[dict[str, Any]],
) -> dict[str, Any]:
    values = feature_payload["feature_values"]
    total_trades = int(values.get("total_trades", 0))
    patterns: list[str] = []
    evidence: list[dict[str, Any]] = []

    if total_trades < 5:
        patterns = ["insufficient_evidence"]
    else:
        escalation = float(values.get("stake_escalation_ratio_after_losses", 0.0))
        losing_streak = int(values.get("longest_losing_streak", 0))
        win_rate = float(values.get("win_rate", 0.0))
        trades_per_minute = float(values.get("trades_per_minute", 0.0))
        revenge_interval = float(values.get("revenge_interval_seconds", 0.0))
        news_pct = float(values.get("trades_within_5min_high_impact_news_pct", 0.0))
        net_pnl = float(values.get("total_net_profit_loss_usd", 0.0))
        avg_session = float(values.get("average_session_duration_seconds", 0.0))

        if escalation >= 1.6 and losing_streak >= 3:
            patterns.append("martingale")
            evidence.append(
                {
                    "pattern": "martingale",
                    "triggering_features": ["stake_escalation_ratio_after_losses", "longest_losing_streak"],
                    "trade_ids": _loss_followup_trade_ids(feature_payload),
                    "explanation": "Stake ratios increase following losses with a multi-loss streak.",
                }
            )

        if escalation >= 1.8 and losing_streak >= 2:
            patterns.append("position_doubling")
            evidence.append(
                {
                    "pattern": "position_doubling",
                    "triggering_features": ["stake_escalation_ratio_after_losses"],
                    "trade_ids": _loss_followup_trade_ids(feature_payload),
                    "explanation": "Repeated stake doubling after losses matches position doubling behavior.",
                }
            )

        if win_rate >= 0.6 and net_pnl > 0:
            patterns.append("anti_martingale")
            evidence.append(
                {
                    "pattern": "anti_martingale",
                    "triggering_features": ["win_rate", "total_net_profit_loss_usd"],
                    "trade_ids": _pick_recent_trade_ids(last_trades),
                    "explanation": "High win rate with positive net P/L aligns with anti-martingale behavior.",
                }
            )

        if revenge_interval > 0 and revenge_interval <= 120:
            patterns.append("revenge_trading")
            evidence.append(
                {
                    "pattern": "revenge_trading",
                    "triggering_features": ["revenge_interval_seconds"],
                    "trade_ids": _revenge_trade_ids(feature_payload),
                    "explanation": "Short intervals after losses indicate rapid re-entry.",
                }
            )

        if news_pct >= 0.2:
            patterns.append("news_chasing")
            evidence.append(
                {
                    "pattern": "news_chasing",
                    "triggering_features": ["trades_within_5min_high_impact_news_pct"],
                    "trade_ids": _news_trade_ids(feature_payload),
                    "explanation": "A sizable portion of trades occur near high-impact news events.",
                }
            )

        if trades_per_minute >= 1.0 and avg_session <= 900:
            patterns.append("scalping")
            evidence.append(
                {
                    "pattern": "scalping",
                    "triggering_features": ["trades_per_minute", "average_session_duration_seconds"],
                    "trade_ids": _pick_recent_trade_ids(last_trades),
                    "explanation": "High trade frequency and short sessions indicate scalping.",
                }
            )

        if not patterns:
            patterns = ["normal"]
            evidence.append(
                {
                    "pattern": "normal",
                    "triggering_features": ["win_rate", "total_net_profit_loss_usd"],
                    "trade_ids": _pick_recent_trade_ids(last_trades),
                    "explanation": "No dominant risky pattern detected in the available data.",
                }
            )

    confidence = "high" if any(p in {"martingale", "position_doubling"} for p in patterns) else "medium"
    return {
        "user_id": user_id,
        "patterns": patterns,
        "evidence": evidence,
        "confidence": confidence,
    }


def classify_patterns(
    *,
    trades: list[dict[str, Any]],
    features_dir: Path,
    output_path: Path,
    llm_log_path: Path,
    provider: str = "mock",
    model: str = "deterministic",
) -> list[dict[str, Any]]:
    trades_by_user: dict[str, list[dict[str, Any]]] = {}
    for trade in trades:
        trades_by_user.setdefault(str(trade["user_id"]), []).append(trade)

    for user_trades in trades_by_user.values():
        user_trades.sort(key=_trade_sort_key)

    results: list[dict[str, Any]] = []
    for feature_file in sorted(features_dir.glob("*.json")):
        payload = json.loads(feature_file.read_text(encoding="utf-8"))
        user_id = str(payload["user_id"])
        last_trades = [_compact_trade(t) for t in trades_by_user.get(user_id, [])][-30:]
        prompt = _build_prompt(user_id, payload, last_trades)

        result = _mock_classify(user_id, payload, last_trades)
        results.append(result)

        log_llm_call(
            llm_log_path,
            stage="PATTERNS_CLASSIFIED",
            user_id=user_id,
            provider=provider,
            model=model,
            prompt=prompt,
            input_artifacts=[str(feature_file)],
            output_artifact=str(output_path),
        )

    output_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    return results
