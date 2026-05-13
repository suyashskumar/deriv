from __future__ import annotations

import json
from pathlib import Path
from typing import Any

RISK_WEIGHTS = {
    "pattern_weights": {
        "martingale": 25,
        "position_doubling": 20,
        "revenge_trading": 15,
        "news_chasing": 10,
        "scalping": 5,
        "anti_martingale": 5,
        "normal": 0,
        "insufficient_evidence": 0,
    },
    "feature_weights": {
        "stake_escalation_ratio_after_losses": 20,
        "trades_per_minute": 10,
        "trades_within_5min_high_impact_news_pct": 20,
        "longest_losing_streak": 2,
        "recent_net_loss_per_50": 1,
        "revenge_interval_seconds": 10,
    },
    "formula_version": "v1.0",
    "tier_thresholds": {
        "low": [0, 24],
        "medium": [25, 49],
        "high": [50, 74],
        "critical": [75, 100],
    },
}


def _cap(value: float, maximum: float) -> float:
    return min(max(value, 0.0), maximum)


def _risk_tier(score: float) -> str:
    if score >= 75:
        return "critical"
    if score >= 50:
        return "high"
    if score >= 25:
        return "medium"
    return "low"


def score_user(feature_payload: dict[str, Any], pattern_payload: dict[str, Any]) -> dict[str, Any]:
    values = feature_payload["feature_values"]
    patterns = [str(p) for p in pattern_payload.get("patterns", [])]

    score = 0.0
    factors: list[dict[str, Any]] = []

    for pattern in patterns:
        weight = RISK_WEIGHTS["pattern_weights"].get(pattern, 0)
        if weight:
            score += weight
            factors.append({"type": "pattern", "pattern": pattern, "weight": weight})

    escalation = float(values.get("stake_escalation_ratio_after_losses", 0.0))
    if escalation > 1.0:
        contribution = _cap((escalation - 1.0) * RISK_WEIGHTS["feature_weights"]["stake_escalation_ratio_after_losses"], 25)
        score += contribution
        if contribution:
            factors.append({
                "type": "feature",
                "feature": "stake_escalation_ratio_after_losses",
                "value": escalation,
                "weight": contribution,
            })

    trades_per_minute = float(values.get("trades_per_minute", 0.0))
    if trades_per_minute > 1.0:
        contribution = _cap((trades_per_minute - 1.0) * RISK_WEIGHTS["feature_weights"]["trades_per_minute"], 15)
        score += contribution
        if contribution:
            factors.append({
                "type": "feature",
                "feature": "trades_per_minute",
                "value": trades_per_minute,
                "weight": contribution,
            })

    news_pct = float(values.get("trades_within_5min_high_impact_news_pct", 0.0))
    if news_pct > 0:
        contribution = _cap(news_pct * RISK_WEIGHTS["feature_weights"]["trades_within_5min_high_impact_news_pct"], 15)
        score += contribution
        if contribution:
            factors.append({
                "type": "feature",
                "feature": "trades_within_5min_high_impact_news_pct",
                "value": news_pct,
                "weight": contribution,
            })

    losing_streak = int(values.get("longest_losing_streak", 0))
    if losing_streak > 0:
        contribution = _cap(losing_streak * RISK_WEIGHTS["feature_weights"]["longest_losing_streak"], 20)
        score += contribution
        if contribution:
            factors.append({
                "type": "feature",
                "feature": "longest_losing_streak",
                "value": losing_streak,
                "weight": contribution,
            })

    net_pnl = float(values.get("total_net_profit_loss_usd", 0.0))
    if net_pnl < 0:
        contribution = _cap(abs(net_pnl) / 50.0 * RISK_WEIGHTS["feature_weights"]["recent_net_loss_per_50"], 15)
        score += contribution
        if contribution:
            factors.append({
                "type": "feature",
                "feature": "total_net_profit_loss_usd",
                "value": net_pnl,
                "weight": contribution,
            })

    revenge_interval = float(values.get("revenge_interval_seconds", 0.0))
    if 0 < revenge_interval <= 120:
        contribution = 10 if revenge_interval <= 60 else 6
        score += contribution
        factors.append({
            "type": "feature",
            "feature": "revenge_interval_seconds",
            "value": revenge_interval,
            "weight": contribution,
        })

    score = round(_cap(score, 100), 6)
    return {
        "user_id": str(feature_payload["user_id"]),
        "risk_score": score,
        "risk_tier": _risk_tier(score),
        "contributing_factors": factors,
        "formula_version": RISK_WEIGHTS["formula_version"],
    }


def compute_risk_scores(
    *,
    features: list[dict[str, Any]],
    patterns: list[dict[str, Any]],
    output_path: Path,
) -> list[dict[str, Any]]:
    pattern_by_user = {str(p["user_id"]): p for p in patterns}
    results: list[dict[str, Any]] = []
    for payload in features:
        user_id = str(payload["user_id"])
        pattern_payload = pattern_by_user.get(user_id, {"user_id": user_id, "patterns": []})
        results.append(score_user(payload, pattern_payload))

    output_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    return results


def write_risk_model_doc(path: Path) -> None:
    lines = [
        "# Risk Model", "", "This file documents the deterministic risk scoring model.", "",
        "## Pattern Weights", "",
    ]
    for name, weight in RISK_WEIGHTS["pattern_weights"].items():
        lines.append(f"- {name}: {weight}")
    lines += ["", "## Feature Weights", ""]
    for name, weight in RISK_WEIGHTS["feature_weights"].items():
        lines.append(f"- {name}: {weight}")
    lines += ["", "## Risk Tiers", ""]
    for tier, bounds in RISK_WEIGHTS["tier_thresholds"].items():
        lines.append(f"- {tier}: {bounds[0]}-{bounds[1]}")
    lines += ["", f"Formula version: {RISK_WEIGHTS['formula_version']}", ""]
    path.write_text("\n".join(lines), encoding="utf-8")
