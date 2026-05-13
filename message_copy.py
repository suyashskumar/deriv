from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from llm_logger import log_llm_call

MESSAGE_TEMPLATES = {
    "soft_nudge": "We are here to support healthy trading habits. Consider setting a small limit or taking a short break if you need one.",
    "deposit_limit_prompt": "You can set a voluntary deposit limit to keep trading within a range that feels comfortable.",
    "cooling_off_period": "A short cooling-off period can help reset and keep decision-making clear. We can help you start one.",
    "human_outreach": "Our support team can help review options and provide guidance. If you would like, we can arrange a check-in.",
}


def _build_prompt(interventions: list[dict[str, Any]]) -> str:
    return (
        "Create empathetic, non-judgmental, concise message copy for each intervention type. "
        "Avoid promises or pressure."
        f" Interventions: {json.dumps(interventions, sort_keys=True)}"
    )


def _mock_generate() -> dict[str, str]:
    return MESSAGE_TEMPLATES.copy()


def generate_message_copy(
    *,
    interventions: list[dict[str, Any]],
    output_dir: Path,
    llm_log_path: Path,
    provider: str = "mock",
    model: str = "deterministic",
) -> dict[str, str]:
    output_dir.mkdir(parents=True, exist_ok=True)
    prompt = _build_prompt(interventions)
    messages = _mock_generate()

    manifest: dict[str, Any] = {"messages": {}}
    for key, text in messages.items():
        path = output_dir / f"{key}.txt"
        path.write_text(text + "\n", encoding="utf-8")
        manifest["messages"][key] = str(path)

    manifest_path = output_dir / "messages.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    log_llm_call(
        llm_log_path,
        stage="MESSAGES_GENERATED",
        user_id=None,
        provider=provider,
        model=model,
        prompt=prompt,
        input_artifacts=["interventions.json"],
        output_artifact=str(output_dir),
    )

    return messages
