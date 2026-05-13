from __future__ import annotations

from typing import Any


def _safe_mean(values: list[float]) -> float:
    if not values:
        return 0.0
    return round(sum(values) / len(values), 6)


def generate_cohort_insights(features: list[dict[str, Any]]) -> list[dict[str, Any]]:
    news_traders = []
    non_news_traders = []
    escalators = []
    non_escalators = []

    for payload in features:
        values = payload["feature_values"]
        news_pct = float(values.get("trades_within_5min_high_impact_news_pct", 0.0))
        win_rate = float(values.get("win_rate", 0.0))
        escalation = float(values.get("stake_escalation_ratio_after_losses", 0.0))
        revenge_interval = float(values.get("revenge_interval_seconds", 0.0))

        if news_pct >= 0.2:
            news_traders.append(win_rate)
        else:
            non_news_traders.append(win_rate)

        if escalation >= 1.5:
            escalators.append(revenge_interval)
        else:
            non_escalators.append(revenge_interval)

    insights: list[dict[str, Any]] = []
    insights.append(
        {
            "metric": "win_rate",
            "cohort": "news_chasing_candidates (news_pct >= 0.2)",
            "comparison_group": "non_news_chasing",
            "values": {
                "cohort_mean": _safe_mean(news_traders),
                "comparison_mean": _safe_mean(non_news_traders),
                "cohort_count": len(news_traders),
                "comparison_count": len(non_news_traders),
            },
            "conclusion": "News-adjacent traders show a different win-rate profile than others.",
        }
    )

    insights.append(
        {
            "metric": "revenge_interval_seconds",
            "cohort": "stake_escalators (escalation >= 1.5)",
            "comparison_group": "non_escalators",
            "values": {
                "cohort_mean": _safe_mean(escalators),
                "comparison_mean": _safe_mean(non_escalators),
                "cohort_count": len(escalators),
                "comparison_count": len(non_escalators),
            },
            "conclusion": "Stake escalators tend to re-enter at a different pace after losses.",
        }
    )

    return insights
