# Feature Definitions

- average_stake_usd = mean(stake_usd)
- stake_escalation_ratio_after_losses = avg(next_stake / prev_loss_stake for each loss-followed trade)
- trades_per_minute = total_trades / active_trading_minutes
- trades_within_5min_high_impact_news_pct = trades_within_5min_high_impact_news / total_trades
- win_rate = wins / total_trades
- revenge_interval_seconds = avg(seconds between a loss close and the next trade open)
- longest_losing_streak = max consecutive losses
- total_trades = count of trades
- total_net_profit_loss_usd = sum(payout_usd - stake_usd)
- average_session_duration_seconds = avg(session end - session start)
