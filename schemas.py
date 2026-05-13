from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any


class Stage(str, Enum):
    INIT = "INIT"
    INPUTS_LOADED = "INPUTS_LOADED"
    DATASET_EXTENDED_OR_VALIDATED = "DATASET_EXTENDED_OR_VALIDATED"
    FEATURES_COMPUTED = "FEATURES_COMPUTED"
    PATTERNS_CLASSIFIED = "PATTERNS_CLASSIFIED"
    RISK_SCORES_COMPUTED = "RISK_SCORES_COMPUTED"
    INTERVENTIONS_GENERATED = "INTERVENTIONS_GENERATED"
    VALIDATION_COMPLETE = "VALIDATION_COMPLETE"
    RESULTS_FINALISED = "RESULTS_FINALISED"


REQUIRED_TRADE_FIELDS = {
    "user_id",
    "trade_id",
    "open_ts",
    "close_ts",
    "instrument",
    "direction",
    "stake_usd",
    "payout_usd",
    "result",
    "session_id",
}

REQUIRED_CALENDAR_FIELDS = {"datetime_utc", "event", "impact"}


@dataclass
class PipelineContext:
    stage: Stage = Stage.INIT
    input_dir: str = "."
    output_dir: str = "outputs"
    trades_raw: dict[str, Any] | None = None
    economic_calendar_raw: list[dict[str, Any]] | None = None
    trades: list[dict[str, Any]] = field(default_factory=list)
    users: list[str] = field(default_factory=list)
    calendar_events: list[dict[str, Any]] = field(default_factory=list)
    run_started_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    metadata: dict[str, Any] = field(default_factory=dict)
