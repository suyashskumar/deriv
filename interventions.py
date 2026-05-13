from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from llm_logger import log_llm_call

INTERVENTION_TYPES = {
    "low": "soft_nudge",
    "medium": "deposit_limit_prompt",
    "high": "cooling_off_period",
    "critical": "human_outreach",
}


def _build_prompt(profiles: list[dict[str, Any]]) -> str:
    return (
        "Create a responsible-trading intervention plan using only the allowed intervention types.\n"
        "Each item must reference the user_id, risk_tier, triggering_patterns, evidence_summary, and recommended_action.\n"
        f"Profiles: {json.dumps(profiles, sort_keys=True)}"
    )


def _mock_generate(profiles: list[dict[str, Any]]) -> list[dict[str, Any]]:
    interventions: list[dict[str, Any]] = []
    for profile in profiles:
        tier = profile["risk_tier"]
        intervention_type = INTERVENTION_TYPES.get(tier, "soft_nudge")
        patterns = profile.get("patterns", [])
        evidence_summary = (
            f"Risk score {profile['risk_score']} with patterns {patterns} and key features "
            f"{profile.get('key_features', {})}."
        )

        recommended_action = {
            "soft_nudge": "Send a gentle reminder about setting limits and taking breaks.",
            "deposit_limit_prompt": "Prompt the user to set a voluntary deposit limit before continuing.",
            "cooling_off_period": "Recommend a short cooling-off period and provide resources.",
            "human_outreach": "Escalate to a human outreach team for proactive support.",
        }[intervention_type]

        interventions.append(
            {
                "user_id": profile["user_id"],
                "risk_tier": tier,
                "intervention_type": intervention_type,
                "triggering_patterns": patterns,
                "evidence_summary": evidence_summary,
                "recommended_action": recommended_action,
            }
        )
    return interventions


def generate_interventions(
    *,
    profiles: list[dict[str, Any]],
    output_path: Path,
    llm_log_path: Path,
    input_artifacts: list[str],
    provider: str = "mock",
    model: str = "deterministic",
) -> list[dict[str, Any]]:
    prompt = _build_prompt(profiles)
    interventions = _mock_generate(profiles)

    output_path.write_text(json.dumps(interventions, indent=2), encoding="utf-8")

    log_llm_call(
        llm_log_path,
        stage="INTERVENTIONS_GENERATED",
        user_id=None,
        provider=provider,
        model=model,
        prompt=prompt,
        input_artifacts=input_artifacts,
        output_artifact=str(output_path),
    )
    return interventions
