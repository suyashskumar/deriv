from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from llm_logger import log_llm_call


def _build_prompt() -> str:
    return (
        "Create a regulatory mapping that connects intervention types to responsible-trading obligations. "
        "Include regulator/framework, obligation name, explanation, intervention type, and citation label."
    )


def _mock_mapping() -> list[dict[str, Any]]:
    return [
        {
            "regulator": "UKGC",
            "obligation": "Customer interaction - identifying harm",
            "explanation": "Prompt early, proportionate interactions when indicators of harm appear.",
            "intervention_type": "soft_nudge",
            "citation": "UKGC-CI-2020",
        },
        {
            "regulator": "UKGC",
            "obligation": "Affordability checks and limits",
            "explanation": "Encourage limits where spend or risk escalates.",
            "intervention_type": "deposit_limit_prompt",
            "citation": "UKGC-AFF-2021",
        },
        {
            "regulator": "ESMA",
            "obligation": "Risk warnings and cooling-off",
            "explanation": "Provide cooling-off options during elevated risk behavior.",
            "intervention_type": "cooling_off_period",
            "citation": "ESMA-CFD-2018",
        },
        {
            "regulator": "UKGC",
            "obligation": "Enhanced customer interaction",
            "explanation": "Escalate to human support when indicators are severe.",
            "intervention_type": "human_outreach",
            "citation": "UKGC-CI-2020-ENH",
        },
    ]


def generate_regulatory_mapping(
    *,
    output_path: Path,
    llm_log_path: Path,
    provider: str = "mock",
    model: str = "deterministic",
) -> list[dict[str, Any]]:
    prompt = _build_prompt()
    mapping = _mock_mapping()
    output_path.write_text(json.dumps(mapping, indent=2), encoding="utf-8")

    log_llm_call(
        llm_log_path,
        stage="REGULATORY_MAPPING_GENERATED",
        user_id=None,
        provider=provider,
        model=model,
        prompt=prompt,
        input_artifacts=[],
        output_artifact=str(output_path),
    )

    return mapping
