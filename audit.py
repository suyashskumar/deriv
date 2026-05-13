from __future__ import annotations

from typing import Any


def _trade_sort_key(trade: dict[str, Any]) -> tuple[str, str]:
    return (str(trade["open_ts"]), str(trade["trade_id"]))


def false_positive_audit(
    *,
    trades: list[dict[str, Any]],
    patterns: list[dict[str, Any]],
) -> dict[str, Any]:
    martingale_user = None
    for entry in patterns:
        if "martingale" in entry.get("patterns", []):
            martingale_user = str(entry["user_id"])
            break

    if not martingale_user:
        return {
            "user_id": None,
            "pattern": "martingale",
            "verified": False,
            "supporting_trade_sequence": [],
            "calculation": "no eligible user",
        }

    user_trades = sorted(
        [t for t in trades if str(t["user_id"]) == martingale_user],
        key=_trade_sort_key,
    )

    supporting_trade_sequence: list[str] = []
    verified = False
    calculation = ""

    for prev_trade, next_trade in zip(user_trades, user_trades[1:]):
        if str(prev_trade["result"]) == "loss":
            prev_stake = float(prev_trade["stake_usd"])
            next_stake = float(next_trade["stake_usd"])
            if next_stake > prev_stake:
                supporting_trade_sequence = [str(prev_trade["trade_id"]), str(next_trade["trade_id"])]
                verified = True
                calculation = f"next_stake {next_stake} > prev_stake {prev_stake} after loss"
                break

    if not verified:
        calculation = "no stake increase after losses found"

    return {
        "user_id": martingale_user,
        "pattern": "martingale",
        "verified": verified,
        "supporting_trade_sequence": supporting_trade_sequence,
        "calculation": calculation,
    }
