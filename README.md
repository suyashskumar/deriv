# Trading Behavior Pipeline

This repository contains a replayable pipeline that ingests anonymized trading-session data, computes deterministic behavioral features, uses staged LLM calls for pattern classification, calculates auditable risk scores in code, and produces a responsible-trading intervention plan ranked by risk.

The pipeline is designed to run end-to-end from a clean checkout. All intermediate artifacts are written to disk so the results are transparent and reproducible.

## What This Pipeline Does

- Loads and validates inputs from [trades.json](trades.json) and [economic_calendar.json](economic_calendar.json)
- Extends the dataset deterministically to at least 8 users and 800 trades
- Computes deterministic per-user features (no LLM used for math)
- Makes one per-user LLM classification call (mocked deterministically by default)
- Computes deterministic risk scores and tiers
- Generates a tiered intervention plan (mocked deterministically by default)
- Runs audit and cohort insights using computed data only
- Logs every LLM call to a JSONL file
- Validates artifact integrity and stage ordering

## Repository Layout

Key files:

- [run_pipeline.py](run_pipeline.py): entrypoint to run the full pipeline
- [validate.py](validate.py): entrypoint to run the full pipeline and validation checks
- [pipeline.py](pipeline.py): stage orchestrator enforcing ordering and outputs
- [features.py](features.py): deterministic feature calculations
- [patterns.py](patterns.py): stage 1 pattern classification prompt and parsing
- [risk_model.py](risk_model.py): deterministic risk scoring and model documentation
- [interventions.py](interventions.py): stage 2 intervention generation
- [audit.py](audit.py): false-positive audit for martingale verification
- [insights.py](insights.py): cohort-level insights based on computed data
- [validation.py](validation.py): validation utilities
- [feature_spec.md](feature_spec.md): explicit feature definitions
- [outputs/](outputs/): generated artifacts

## Quick Start

### 1) Set up a Python environment

A virtual environment is recommended.

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

### 2) Run the pipeline

```powershell
python run_pipeline.py
```

This command executes every stage and writes artifacts into [outputs/](outputs/).

### 3) Validate outputs

```powershell
python validate.py
```

This command re-runs the pipeline and validates:

- artifact existence and JSON validity
- per-user feature files
- pattern labels and evidence fields
- deterministic risk score reproducibility
- intervention references to valid users and patterns
- LLM call logs (one per user + intervention stage)
- stage ordering and final state
- `u_001` classification requirement when the public fixture is present

## Make Target

If you have `make` installed, you can run:

```bash
make validate
```

This is equivalent to `python validate.py`.

## Stages

The pipeline enforces the following stages in order:

```text
INIT
 -> INPUTS_LOADED
 -> DATASET_EXTENDED_OR_VALIDATED
 -> FEATURES_COMPUTED
 -> PATTERNS_CLASSIFIED
 -> RISK_SCORES_COMPUTED
 -> INTERVENTIONS_GENERATED
 -> VALIDATION_COMPLETE
 -> RESULTS_FINALISED
```

Each stage must complete before the next starts. This ensures deterministic features and risk scores exist before interventions are produced.

## Deterministic Feature Engineering

For each user, the pipeline computes:

- average stake
- stake escalation ratio after losses
- trades per minute
- percentage of trades within 5 minutes of high-impact news
- win rate
- revenge interval
- longest losing streak
- total trades
- total net profit or loss
- average session duration

See [feature_spec.md](feature_spec.md) for formula definitions.

## Pattern Detection (Stage 1)

Each user gets one classification call, with:

- the feature vector
- the last 30 trades (compact form)
- the controlled vocabulary and label definitions

Allowed labels:

- martingale
- anti_martingale
- revenge_trading
- news_chasing
- scalping
- position_doubling
- normal
- insufficient_evidence

Outputs are stored in [outputs/patterns.json](outputs/patterns.json) and include evidence and confidence.

## Risk Scoring (Deterministic)

Risk scores are computed in code and stored in [outputs/risk_scores.json](outputs/risk_scores.json).

The scoring weights and tiers are documented in [outputs/risk_model.md](outputs/risk_model.md).

## Interventions (Stage 2)

Interventions are generated in a single call using all profiles and deterministic risk scores. Allowed intervention types:

- soft_nudge
- deposit_limit_prompt
- cooling_off_period
- human_outreach

Outputs are stored in [outputs/interventions.json](outputs/interventions.json).

## Audit and Insights

- False-positive audit output: [outputs/false_positive_audit.json](outputs/false_positive_audit.json)
- Cohort insights output: [outputs/cohort_insights.json](outputs/cohort_insights.json)

Both are computed deterministically from the trade ledger and features.

## LLM Call Logging

Every LLM call is logged to [outputs/llm_calls.jsonl](outputs/llm_calls.jsonl) with:

- stage
- user_id
- timestamp
- provider
- model
- prompt hash
- input artifacts
- output artifact

The current implementation uses deterministic mock calls by default. If you want live provider integration, wire your provider credentials and update [patterns.py](patterns.py) and [interventions.py](interventions.py).

## Notes

- This repo intentionally writes all generated files to [outputs/](outputs/) so the evaluator can delete and regenerate artifacts.
- The pipeline is deterministic, so repeated runs on the same inputs produce identical outputs.
- The validator ensures `u_001` is flagged as `martingale` or `position_doubling` when the sample fixture is present.
