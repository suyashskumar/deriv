from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ArtifactPaths:
    input_dir: Path
    output_dir: Path

    @property
    def trades_json(self) -> Path:
        return self.input_dir / "trades.json"

    @property
    def economic_calendar_json(self) -> Path:
        return self.input_dir / "economic_calendar.json"

    @property
    def run_state_json(self) -> Path:
        return self.output_dir / "run_state.json"

    @property
    def features_dir(self) -> Path:
        return self.output_dir / "features"

    @property
    def messages_dir(self) -> Path:
        return self.output_dir / "messages"

    @property
    def artifacts_dir(self) -> Path:
        return self.output_dir

    @property
    def patterns_json(self) -> Path:
        return self.output_dir / "patterns.json"

    @property
    def risk_scores_json(self) -> Path:
        return self.output_dir / "risk_scores.json"

    @property
    def interventions_json(self) -> Path:
        return self.output_dir / "interventions.json"

    @property
    def false_positive_audit_json(self) -> Path:
        return self.output_dir / "false_positive_audit.json"

    @property
    def cohort_insights_json(self) -> Path:
        return self.output_dir / "cohort_insights.json"

    @property
    def llm_calls_jsonl(self) -> Path:
        return self.output_dir / "llm_calls.jsonl"

    @property
    def risk_model_md(self) -> Path:
        return self.output_dir / "risk_model.md"

    @property
    def regulatory_mapping_json(self) -> Path:
        return self.output_dir / "regulatory_mapping.json"