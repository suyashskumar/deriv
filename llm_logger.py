from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _iso_z() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def prompt_hash(prompt: str) -> str:
    return hashlib.sha256(prompt.encode("utf-8")).hexdigest()


def log_llm_call(
    log_path: Path,
    *,
    stage: str,
    user_id: str | None,
    provider: str,
    model: str,
    prompt: str,
    input_artifacts: list[str],
    output_artifact: str,
    extra: dict[str, Any] | None = None,
) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    payload: dict[str, Any] = {
        "stage": stage,
        "user_id": user_id,
        "timestamp": _iso_z(),
        "provider": provider,
        "model": model,
        "prompt_hash": prompt_hash(prompt),
        "input_artifacts": input_artifacts,
        "output_artifact": output_artifact,
    }
    if extra:
        payload["extra"] = extra

    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(payload) + "\n")
