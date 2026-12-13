"""Donchian trend breakout (long-only, slow).

Enter when the close is above the highest close of the previous `entry_n` bars and above the `trend` SMA.
Exit when the close is below the lowest close of the previous `exit_n` bars (a trailing channel stop).
Signals fire at the close of bar t and fill from bar t+1. Nothing is emitted until `max(entry_n, exit_n, trend)`
bars of history exist. State is per symbol and incremental, so nothing depends on future bars. The channels
exclude the current bar, so a breakout means the close exceeds every close of the lookback window.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from algo_engine.strategy.base import (
    Action, Bar, HistoryView, ParamError, PortfolioView, Signal, Strategy, StrategyContext, StrategyParams,
)
from algo_engine.strategy.registry import register_strategy


@dataclass(frozen=True)
class DonchianTrendParams(StrategyParams):
    entry_n: int = 100
    exit_n: int = 50
    trend: int = 200

    def __post_init__(self) -> None:
        for key in ("entry_n", "exit_n", "trend"):
            value = getattr(self, key)
            if not isinstance(value, int) or isinstance(value, bool) or value < 2:
                raise ParamError(f"{key} must be an integer >= 2, got {value!r}")
        if self.exit_n > self.entry_n:
            raise ParamError(f"exit_n ({self.exit_n}) must not exceed entry_n ({self.entry_n})")


@dataclass
class _SymbolState:
    closes: deque  # the most recent `keep` closes, current bar included
    trend_sum: float = 0.0


@register_strategy("donchian_trend")
class DonchianTrend(Strategy):
    params_cls = DonchianTrendParams
    params: DonchianTrendParams

    def __init__(self, params: StrategyParams) -> None:
        super().__init__(params)
        self._state: dict[int, _SymbolState] = {}
        self._keep = max(params.entry_n, params.exit_n, params.trend) + 1

    def on_start(self, ctx: StrategyContext) -> None:
        self._state = {}

    def on_bar(self, bar: Bar, history: HistoryView, portfolio: PortfolioView) -> list[Signal]:
        p = self.params
        st = self._state.setdefault(bar.fin_code, _SymbolState(deque()))
        st.closes.append(bar.close)
        if len(st.closes) > self._keep:
            st.closes.popleft()
        if len(st.closes) < self._keep:
            return []
        closes = list(st.closes)
        prior = closes[:-1]
        trend_sma = sum(closes[-p.trend:]) / p.trend
        held = portfolio.position_qty(bar.fin_code) > 0
        if not held and bar.close > max(prior[-p.entry_n:]) and bar.close > trend_sma:
            return [Signal(bar.fin_code, bar.trading_date, Action.ENTER_LONG, self.name,
                           f"close above {p.entry_n}-bar high and SMA{p.trend}")]
        if held and bar.close < min(prior[-p.exit_n:]):
            return [Signal(bar.fin_code, bar.trading_date, Action.EXIT_LONG, self.name,
                           f"close below {p.exit_n}-bar low")]
        return []
