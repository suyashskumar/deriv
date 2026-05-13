from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from schemas import REQUIRED_CALENDAR_FIELDS, REQUIRED_TRADE_FIELDS
from risk_model import score_user
from paths import ArtifactPaths

ALLOWED_PATTERNS = {
    "martingale",
    "anti_martingale",
    "revenge_trading",
    "news_chasing",
    "scalping",
    "position_doubling",
    "normal",
    "insufficient_evidence",
}

ALLOWED_INTERVENTIONS = {
    "soft_nudge",
    "deposit_limit_prompt",
    "cooling_off_period",
    "human_outreach",
}


def parse_iso8601(value: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Expected non-empty ISO-8601 string")
    normalized = value.replace("Z", "+00:00")
    return datetime.fromisoformat(normalized)


def validate_trades_payload(payload: dict[str, Any]) -> None:
    if not isinstance(payload, dict):
        raise ValueError("trades.json must contain a JSON object")
    if "trades" not in payload:
        raise ValueError("trades.json must contain top-level key 'trades'")
    if not isinstance(payload["trades"], list):
        raise ValueError("'trades' must be a list")

    for idx, trade in enumerate(payload["trades"]):
        if not isinstance(trade, dict):
            raise ValueError(f"Trade at index {idx} must be an object")
        missing = REQUIRED_TRADE_FIELDS - trade.keys()
        if missing:
            raise ValueError(f"Trade at index {idx} is missing fields: {sorted(missing)}")
        parse_iso8601(str(trade["open_ts"]))
        parse_iso8601(str(trade["close_ts"]))

        for field in ("stake_usd", "payout_usd"):
            if not isinstance(trade[field], (int, float)):
                raise ValueError(f"Trade at index {idx}: {field} must be numeric")

        if trade["result"] not in {"win", "loss"}:
            raise ValueError(f"Trade at index {idx}: result must be 'win' or 'loss'")


def validate_calendar_payload(payload: Any) -> None:
    if not isinstance(payload, list):
        raise ValueError("economic_calendar.json must contain a JSON array")

    for idx, event in enumerate(payload):
        if not isinstance(event, dict):
            raise ValueError(f"Calendar event at index {idx} must be an object")
        missing = REQUIRED_CALENDAR_FIELDS - event.keys()
        if missing:
            raise ValueError(f"Calendar event at index {idx} is missing fields: {sorted(missing)}")
        parse_iso8601(str(event["datetime_utc"]))
        if event["impact"] not in {"low", "medium", "high"}:
            raise ValueError(f"Calendar event at index {idx}: impact must be low/medium/high")


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def validate_pipeline_outputs(paths: ArtifactPaths, users: list[str]) -> None:
    required_paths = [
        paths.features_dir,
        paths.patterns_json,
        paths.risk_scores_json,
        paths.risk_model_md,
        paths.interventions_json,
        paths.llm_calls_jsonl,
        paths.false_positive_audit_json,
        paths.cohort_insights_json,
        paths.messages_dir,
        paths.regulatory_mapping_json,
        paths.run_state_json,
    ]

    for path in required_paths:
        if not path.exists():
            raise ValueError(f"Missing required artifact: {path}")

    for user_id in users:
        feature_path = paths.features_dir / f"{user_id}.json"
        if not feature_path.exists():
            raise ValueError(f"Missing feature file for {user_id}")

    patterns_payload = _read_json(paths.patterns_json)
    scores_payload = _read_json(paths.risk_scores_json)
    interventions_payload = _read_json(paths.interventions_json)
    audit_payload = _read_json(paths.false_positive_audit_json)
    insights_payload = _read_json(paths.cohort_insights_json)

    if not isinstance(patterns_payload, list):
        raise ValueError("patterns.json must contain a list")
    if not isinstance(scores_payload, list):
        raise ValueError("risk_scores.json must contain a list")
    if not isinstance(interventions_payload, list):
        raise ValueError("interventions.json must contain a list")
    if not isinstance(insights_payload, list):
        raise ValueError("cohort_insights.json must contain a list")
    if not isinstance(audit_payload, dict):
        raise ValueError("false_positive_audit.json must contain an object")

    pattern_by_user = {p.get("user_id"): p for p in patterns_payload}
    score_by_user = {s.get("user_id"): s for s in scores_payload}

    for user_id in users:
        if user_id not in pattern_by_user:
            raise ValueError(f"Missing pattern entry for {user_id}")
        if user_id not in score_by_user:
            raise ValueError(f"Missing risk score entry for {user_id}")

    for entry in patterns_payload:
        patterns = entry.get("patterns", [])
        if not patterns:
            raise ValueError(f"Pattern entry for {entry.get('user_id')} has no patterns")
        for pattern in patterns:
            if pattern not in ALLOWED_PATTERNS:
                raise ValueError(f"Invalid pattern {pattern} for {entry.get('user_id')}")

    for entry in interventions_payload:
        user_id = entry.get("user_id")
        if user_id not in users:
            raise ValueError(f"Intervention references unknown user {user_id}")
        intervention_type = entry.get("intervention_type")
        if intervention_type not in ALLOWED_INTERVENTIONS:
            raise ValueError(f"Invalid intervention type {intervention_type}")
        if not entry.get("triggering_patterns"):
            raise ValueError(f"Intervention for {user_id} missing triggering_patterns")
        if not entry.get("evidence_summary"):
            raise ValueError(f"Intervention for {user_id} missing evidence_summary")

    for user_id in users:
        feature_path = paths.features_dir / f"{user_id}.json"
        feature_payload = _read_json(feature_path)
        expected_score = score_user(feature_payload, pattern_by_user[user_id])
        actual_score = score_by_user[user_id]
        if round(expected_score["risk_score"], 6) != round(actual_score["risk_score"], 6):
            raise ValueError(f"Risk score mismatch for {user_id}")
        if expected_score["risk_tier"] != actual_score["risk_tier"]:
            raise ValueError(f"Risk tier mismatch for {user_id}")

    if "user_id" in audit_payload and audit_payload["user_id"]:
        if audit_payload["user_id"] not in users:
            raise ValueError("false_positive_audit.json references unknown user")

    run_state = _read_json(paths.run_state_json)
    if run_state.get("stage") not in {
        "INTERVENTIONS_GENERATED",
        "VALIDATION_COMPLETE",
        "RESULTS_FINALISED",
    }:
        raise ValueError("run_state.json stage must be INTERVENTIONS_GENERATED or later")

    llm_lines = paths.llm_calls_jsonl.read_text(encoding="utf-8").strip().splitlines()
    if len(llm_lines) < len(users) + 1:
        raise ValueError("llm_calls.jsonl must include one entry per user plus interventions")

    llm_payloads = [json.loads(line) for line in llm_lines if line.strip()]
    stages = {entry.get("stage") for entry in llm_payloads}
    for required_stage in {"MESSAGES_GENERATED", "REGULATORY_MAPPING_GENERATED"}:
        if required_stage not in stages:
            raise ValueError(f"llm_calls.jsonl missing {required_stage} entry")

    if "u_001" in users:
        u001_patterns = pattern_by_user["u_001"].get("patterns", [])
        if not ({"martingale", "position_doubling"} & set(u001_patterns)):
            raise ValueError("u_001 must be flagged as martingale or position_doubling")
