"""RSI pullback (long-only mean reversion inside an uptrend).

Enter when the close is above the trend SMA and the short Wilder RSI drops below `entry_rsi` (a short-term
oversold dip in a rising market). Exit when RSI rises above `exit_rsi`, or when the close falls below the
trend SMA (the uptrend is gone). Signals fire at the close of bar t and fill from bar t+1. No signal until
the trend SMA and the RSI are both warmed up. State is updated incrementally per symbol, so nothing can
depend on future bars. RSI follows the Wilder convention used in `indicators.core.rsi`
(SMA-seeded over the first `rsi_period` changes, then smoothed).
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

from algo_engine.strategy.base import (
    Action, Bar, HistoryView, ParamError, PortfolioView, Signal, Strategy, StrategyContext, StrategyParams,
)
from algo_engine.strategy.registry import register_strategy


@dataclass(frozen=True)
class RsiPullbackParams(StrategyParams):
    trend: int = 200
    rsi_period: int = 2
    entry_rsi: float = 10.0
    exit_rsi: float = 70.0

    def __post_init__(self) -> None:
        for key in ("trend", "rsi_period"):
            value = getattr(self, key)
            if not isinstance(value, int) or isinstance(value, bool) or value < 2:
                raise ParamError(f"{key} must be an integer >= 2, got {value!r}")
        for key in ("entry_rsi", "exit_rsi"):
            value = getattr(self, key)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 < value < 100:
                raise ParamError(f"{key} must be a number in (0, 100), got {value!r}")
        if self.entry_rsi >= self.exit_rsi:
            raise ParamError(f"entry_rsi ({self.entry_rsi}) must be below exit_rsi ({self.exit_rsi})")


@dataclass
class _SymbolState:
    window: deque
    total: float = 0.0
    prev_close: float | None = None
    changes: int = 0
    gain_sum: float = 0.0
    loss_sum: float = 0.0
    avg_gain: float = 0.0
    avg_loss: float = 0.0
    rsi: float | None = field(default=None)


@register_strategy("rsi_pullback")
class RsiPullback(Strategy):
    params_cls = RsiPullbackParams
    params: RsiPullbackParams

    def __init__(self, params: StrategyParams) -> None:
        super().__init__(params)
        self._state: dict[int, _SymbolState] = {}

    def on_start(self, ctx: StrategyContext) -> None:
        self._state = {}

    def _update(self, st: _SymbolState, close: float) -> None:
        n = self.params.rsi_period
        if len(st.window) == self.params.trend:
            st.total -= st.window.popleft()
        st.window.append(close)
        st.total += close
        if st.prev_close is not None:
            change = close - st.prev_close
            gain, loss = max(change, 0.0), max(-change, 0.0)
            st.changes += 1
            if st.changes <= n:
                st.gain_sum += gain
                st.loss_sum += loss
                if st.changes == n:
                    st.avg_gain, st.avg_loss = st.gain_sum / n, st.loss_sum / n
            else:
                st.avg_gain = (st.avg_gain * (n - 1) + gain) / n
                st.avg_loss = (st.avg_loss * (n - 1) + loss) / n
            if st.changes >= n:
                if st.avg_loss == 0.0:
                    st.rsi = 100.0 if st.avg_gain > 0 else 50.0
                else:
                    st.rsi = 100.0 - 100.0 / (1.0 + st.avg_gain / st.avg_loss)
        st.prev_close = close

    def on_bar(self, bar: Bar, history: HistoryView, portfolio: PortfolioView) -> list[Signal]:
        st = self._state.setdefault(bar.fin_code, _SymbolState(deque()))
        self._update(st, bar.close)
        if len(st.window) < self.params.trend or st.rsi is None:
            return []
        trend_sma = st.total / self.params.trend
        held = portfolio.position_qty(bar.fin_code) > 0
        if not held and bar.close > trend_sma and st.rsi < self.params.entry_rsi:
            return [Signal(bar.fin_code, bar.trading_date, Action.ENTER_LONG, self.name,
                           f"RSI{self.params.rsi_period}={st.rsi:.1f} < {self.params.entry_rsi} above SMA{self.params.trend}")]
        if held and (st.rsi > self.params.exit_rsi or bar.close < trend_sma):
            why = f"RSI{self.params.rsi_period}={st.rsi:.1f} > {self.params.exit_rsi}" if st.rsi > self.params.exit_rsi \
                else f"close below SMA{self.params.trend}"
            return [Signal(bar.fin_code, bar.trading_date, Action.EXIT_LONG, self.name, why)]
        return []
