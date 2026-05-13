from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from audit import false_positive_audit
from dataset_ops import extend_or_validate_dataset
from features import compute_and_write_all_user_features
from insights import generate_cohort_insights
from interventions import generate_interventions
from message_copy import generate_message_copy
from patterns import classify_patterns
from paths import ArtifactPaths
from regulatory_mapping import generate_regulatory_mapping
from risk_model import compute_risk_scores, write_risk_model_doc
from schemas import PipelineContext, Stage
from validation import (
    validate_calendar_payload,
    validate_pipeline_outputs,
    validate_trades_payload,
)


class PipelineError(RuntimeError):
    pass


class TradingPipeline:
    def __init__(self, input_dir: str = ".", output_dir: str = "outputs") -> None:
        self.ctx = PipelineContext(input_dir=input_dir, output_dir=output_dir)
        self.paths = ArtifactPaths(Path(input_dir), Path(output_dir))
        self.paths.output_dir.mkdir(parents=True, exist_ok=True)
        self.paths.features_dir.mkdir(parents=True, exist_ok=True)
        self.paths.messages_dir.mkdir(parents=True, exist_ok=True)

    def _advance(self, expected: Stage, next_stage: Stage) -> None:
        if self.ctx.stage != expected:
            raise PipelineError(
                f"Invalid stage transition: expected {expected.value}, got {self.ctx.stage.value}"
            )
        self.ctx.stage = next_stage
        self._write_run_state()

    def _write_run_state(self) -> None:
        payload = {
            "stage": self.ctx.stage.value,
            "run_started_at": self.ctx.run_started_at,
            "input_dir": self.ctx.input_dir,
            "output_dir": self.ctx.output_dir,
            "trades_loaded": len(self.ctx.trades),
            "users_loaded": len(self.ctx.users),
            "calendar_events_loaded": len(self.ctx.calendar_events),
            "metadata": self.ctx.metadata,
        }
        self.paths.run_state_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def _load_json(self, path: Path) -> Any:
        if not path.exists():
            raise FileNotFoundError(f"Missing required file: {path}")
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)

    def load_inputs(self) -> None:
        if self.ctx.stage != Stage.INIT:
            raise PipelineError("load_inputs() must start from INIT")

        trades_payload = self._load_json(self.paths.trades_json)
        calendar_payload = self._load_json(self.paths.economic_calendar_json)

        validate_trades_payload(trades_payload)
        validate_calendar_payload(calendar_payload)

        self.ctx.trades_raw = trades_payload
        self.ctx.economic_calendar_raw = calendar_payload
        self.ctx.trades = sorted(
            trades_payload["trades"],
            key=lambda t: (str(t["open_ts"]), str(t["trade_id"])),
        )
        self.ctx.calendar_events = sorted(calendar_payload, key=lambda e: str(e["datetime_utc"]))
        self.ctx.users = sorted({str(t["user_id"]) for t in self.ctx.trades})

        self.ctx.metadata["trade_count"] = len(self.ctx.trades)
        self.ctx.metadata["user_count"] = len(self.ctx.users)
        self.ctx.metadata["calendar_event_count"] = len(self.ctx.calendar_events)
        self.ctx.metadata["loaded_trade_ids"] = [str(t["trade_id"]) for t in self.ctx.trades[:10]]

        self._advance(Stage.INIT, Stage.INPUTS_LOADED)

    def validate_and_extend_dataset(self) -> None:
        if self.ctx.stage != Stage.INPUTS_LOADED:
            raise PipelineError("validate_and_extend_dataset() requires INPUTS_LOADED")

        validate_trades_payload(self.ctx.trades_raw or {})
        validate_calendar_payload(self.ctx.economic_calendar_raw or [])

        extended_trades, summary = extend_or_validate_dataset(
            trades_payload=self.ctx.trades_raw or {"trades": []},
            economic_calendar=self.ctx.economic_calendar_raw or [],
            min_users=8,
            min_trades=800,
        )

        self.ctx.trades = extended_trades
        self.ctx.users = sorted({str(t["user_id"]) for t in self.ctx.trades})
        self.ctx.calendar_events = sorted(self.ctx.calendar_events, key=lambda e: str(e["datetime_utc"]))

        self.ctx.metadata["dataset_summary"] = summary
        self.ctx.metadata["final_trade_count"] = len(self.ctx.trades)
        self.ctx.metadata["final_user_count"] = len(self.ctx.users)

        dataset_artifact = {
            "trades": self.ctx.trades,
            "economic_calendar": self.ctx.calendar_events,
            "summary": summary,
        }
        (self.paths.artifacts_dir / "dataset_extended.json").write_text(
            json.dumps(dataset_artifact, indent=2),
            encoding="utf-8",
        )

        self._advance(Stage.INPUTS_LOADED, Stage.DATASET_EXTENDED_OR_VALIDATED)

    def compute_features(self) -> None:
        if self.ctx.stage != Stage.DATASET_EXTENDED_OR_VALIDATED:
            raise PipelineError("compute_features() requires DATASET_EXTENDED_OR_VALIDATED")

        feature_summary = compute_and_write_all_user_features(
            trades=self.ctx.trades,
            economic_calendar=self.ctx.calendar_events,
            output_dir=self.paths.features_dir,
        )

        self.ctx.metadata["feature_summary"] = feature_summary
        self.ctx.metadata["feature_files_written"] = feature_summary["feature_files_written"]
        self.ctx.metadata["feature_user_count"] = feature_summary["user_count"]

        self._advance(Stage.DATASET_EXTENDED_OR_VALIDATED, Stage.FEATURES_COMPUTED)

    def classify_patterns(self) -> None:
        if self.ctx.stage != Stage.FEATURES_COMPUTED:
            raise PipelineError("classify_patterns() requires FEATURES_COMPUTED")

        patterns = classify_patterns(
            trades=self.ctx.trades,
            features_dir=self.paths.features_dir,
            output_path=self.paths.patterns_json,
            llm_log_path=self.paths.llm_calls_jsonl,
        )
        self.ctx.metadata["patterns_count"] = len(patterns)
        self._advance(Stage.FEATURES_COMPUTED, Stage.PATTERNS_CLASSIFIED)

    def compute_risk_scores(self) -> None:
        if self.ctx.stage != Stage.PATTERNS_CLASSIFIED:
            raise PipelineError("compute_risk_scores() requires PATTERNS_CLASSIFIED")

        feature_payloads = [
            json.loads(path.read_text(encoding="utf-8"))
            for path in sorted(self.paths.features_dir.glob("*.json"))
        ]
        patterns_payload = json.loads(self.paths.patterns_json.read_text(encoding="utf-8"))

        scores = compute_risk_scores(
            features=feature_payloads,
            patterns=patterns_payload,
            output_path=self.paths.risk_scores_json,
        )
        write_risk_model_doc(self.paths.risk_model_md)
        self.ctx.metadata["risk_scores_count"] = len(scores)
        self._advance(Stage.PATTERNS_CLASSIFIED, Stage.RISK_SCORES_COMPUTED)

    def generate_interventions(self) -> None:
        if self.ctx.stage != Stage.RISK_SCORES_COMPUTED:
            raise PipelineError("generate_interventions() requires RISK_SCORES_COMPUTED")

        feature_payloads = [
            json.loads(path.read_text(encoding="utf-8"))
            for path in sorted(self.paths.features_dir.glob("*.json"))
        ]
        patterns_payload = json.loads(self.paths.patterns_json.read_text(encoding="utf-8"))
        scores_payload = json.loads(self.paths.risk_scores_json.read_text(encoding="utf-8"))

        patterns_by_user = {p["user_id"]: p for p in patterns_payload}
        scores_by_user = {s["user_id"]: s for s in scores_payload}

        profiles: list[dict[str, Any]] = []
        for payload in feature_payloads:
            user_id = payload["user_id"]
            score = scores_by_user.get(user_id, {})
            patterns = patterns_by_user.get(user_id, {})
            profiles.append(
                {
                    "user_id": user_id,
                    "risk_score": score.get("risk_score"),
                    "risk_tier": score.get("risk_tier"),
                    "patterns": patterns.get("patterns", []),
                    "key_features": {
                        "stake_escalation_ratio_after_losses": payload["feature_values"].get(
                            "stake_escalation_ratio_after_losses"
                        ),
                        "trades_within_5min_high_impact_news_pct": payload["feature_values"].get(
                            "trades_within_5min_high_impact_news_pct"
                        ),
                        "trades_per_minute": payload["feature_values"].get("trades_per_minute"),
                        "longest_losing_streak": payload["feature_values"].get("longest_losing_streak"),
                        "total_net_profit_loss_usd": payload["feature_values"].get("total_net_profit_loss_usd"),
                    },
                }
            )

        interventions = generate_interventions(
            profiles=profiles,
            output_path=self.paths.interventions_json,
            llm_log_path=self.paths.llm_calls_jsonl,
            input_artifacts=[
                str(self.paths.features_dir),
                str(self.paths.patterns_json),
                str(self.paths.risk_scores_json),
            ],
        )
        self.ctx.metadata["interventions_count"] = len(interventions)
        self._advance(Stage.RISK_SCORES_COMPUTED, Stage.INTERVENTIONS_GENERATED)

    def run_audit_and_insights(self) -> None:
        if self.ctx.stage != Stage.INTERVENTIONS_GENERATED:
            raise PipelineError("run_audit_and_insights() requires INTERVENTIONS_GENERATED")

        patterns_payload = json.loads(self.paths.patterns_json.read_text(encoding="utf-8"))
        feature_payloads = [
            json.loads(path.read_text(encoding="utf-8"))
            for path in sorted(self.paths.features_dir.glob("*.json"))
        ]

        audit_payload = false_positive_audit(trades=self.ctx.trades, patterns=patterns_payload)
        self.paths.false_positive_audit_json.write_text(
            json.dumps(audit_payload, indent=2), encoding="utf-8"
        )

        insights_payload = generate_cohort_insights(feature_payloads)
        self.paths.cohort_insights_json.write_text(
            json.dumps(insights_payload, indent=2), encoding="utf-8"
        )

        interventions_payload = json.loads(self.paths.interventions_json.read_text(encoding="utf-8"))
        generate_message_copy(
            interventions=interventions_payload,
            output_dir=self.paths.messages_dir,
            llm_log_path=self.paths.llm_calls_jsonl,
        )

        generate_regulatory_mapping(
            output_path=self.paths.regulatory_mapping_json,
            llm_log_path=self.paths.llm_calls_jsonl,
        )

    def validate_results(self) -> None:
        if self.ctx.stage != Stage.INTERVENTIONS_GENERATED:
            raise PipelineError("validate_results() requires INTERVENTIONS_GENERATED")
        validate_pipeline_outputs(self.paths, self.ctx.users)
        self._advance(Stage.INTERVENTIONS_GENERATED, Stage.VALIDATION_COMPLETE)

    def finalize(self) -> None:
        if self.ctx.stage != Stage.VALIDATION_COMPLETE:
            raise PipelineError("finalize() requires VALIDATION_COMPLETE")
        self._advance(Stage.VALIDATION_COMPLETE, Stage.RESULTS_FINALISED)

    def run_through_step3(self) -> PipelineContext:
        self.load_inputs()
        self.validate_and_extend_dataset()
        self.compute_features()
        return self.ctx

    def run_all(self) -> PipelineContext:
        self.load_inputs()
        self.validate_and_extend_dataset()
        self.compute_features()
        self.classify_patterns()
        self.compute_risk_scores()
        self.generate_interventions()
        self.run_audit_and_insights()
        self.validate_results()
        self.finalize()
        return self.ctx

    def export_context(self) -> dict[str, Any]:
        return {
            "stage": self.ctx.stage.value,
            "input_dir": self.ctx.input_dir,
            "output_dir": self.ctx.output_dir,
            "trades": len(self.ctx.trades),
            "users": self.ctx.users,
            "calendar_events": len(self.ctx.calendar_events),
            "metadata": self.ctx.metadata,
        }