from __future__ import annotations

import json
from pathlib import Path

from pipeline import TradingPipeline
from schemas import Stage
from validation import validate_pipeline_outputs


REQUIRED_FEATURE_KEYS = {
    "average_stake_usd",
    "stake_escalation_ratio_after_losses",
    "trades_per_minute",
    "trades_within_5min_high_impact_news_pct",
    "win_rate",
    "revenge_interval_seconds",
    "longest_losing_streak",
    "total_trades",
    "total_net_profit_loss_usd",
    "average_session_duration_seconds",
}


def main() -> None:
    pipeline = TradingPipeline(input_dir=".", output_dir="outputs")
    ctx = pipeline.run_all()

    assert ctx.stage == Stage.RESULTS_FINALISED, ctx.stage

    features_dir = Path("outputs") / "features"
    assert features_dir.exists(), "features/ was not created"

    feature_files = sorted(features_dir.glob("*.json"))
    assert len(feature_files) == len(ctx.users), (
        f"expected one feature file per user ({len(ctx.users)}), got {len(feature_files)}"
    )

    for user_id in ctx.users:
        path = features_dir / f"{user_id}.json"
        assert path.exists(), f"missing feature file for {user_id}"
        payload = json.loads(path.read_text(encoding="utf-8"))
        assert payload["user_id"] == user_id
        assert payload["stage"] == "FEATURES_COMPUTED"
        assert "feature_values" in payload
        assert REQUIRED_FEATURE_KEYS.issubset(payload["feature_values"].keys()), (
            f"feature file for {user_id} is missing required keys"
        )
        assert payload["source_support"]["total_trades"] == payload["feature_values"]["total_trades"]

    validate_pipeline_outputs(pipeline.paths, ctx.users)
    print("Validation passed.")


if __name__ == "__main__":
    main()