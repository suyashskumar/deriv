from __future__ import annotations

import argparse
import json

from pipeline import TradingPipeline


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the full trading behavior pipeline")
    parser.add_argument("--input-dir", default=".", help="Directory containing trades.json and economic_calendar.json")
    parser.add_argument("--output-dir", default="outputs", help="Directory for generated artifacts")
    args = parser.parse_args()

    pipeline = TradingPipeline(input_dir=args.input_dir, output_dir=args.output_dir)
    ctx = pipeline.run_all()

    summary = {
        "stage": ctx.stage.value,
        "users": ctx.users,
        "trade_count": len(ctx.trades),
        "calendar_event_count": len(ctx.calendar_events),
        "features_dir": f"{args.output_dir}/features",
        "patterns_path": f"{args.output_dir}/patterns.json",
        "risk_scores_path": f"{args.output_dir}/risk_scores.json",
        "interventions_path": f"{args.output_dir}/interventions.json",
        "run_state_path": f"{args.output_dir}/run_state.json",
    }
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()