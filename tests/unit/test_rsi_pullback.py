import numpy as np
import pytest
from _harness import bars_frame, run

from algo_engine.indicators import rsi
from algo_engine.strategy import Action, ParamError, create_strategy
from algo_engine.strategy.rsi_pullback import RsiPullback

CFG = {"name": "rsi_pullback", "params": {"trend": 20, "rsi_period": 2, "entry_rsi": 20, "exit_rsi": 80}}


def test_registered_with_defaults():
    assert create_strategy({"name": "rsi_pullback"}).params.as_dict() == {
        "trend": 200, "rsi_period": 2, "entry_rsi": 10.0, "exit_rsi": 70.0}


@pytest.mark.parametrize("params", [{"trend": 1}, {"rsi_period": 1}, {"entry_rsi": 0}, {"exit_rsi": 100},
                                    {"entry_rsi": 60, "exit_rsi": 50}, {"trend": 2.5}])
def test_invalid_params_rejected(params):
    with pytest.raises(ParamError):
        create_strategy({"name": "rsi_pullback", "params": params})


def test_enters_on_dip_in_uptrend_and_exits_on_rebound():
    closes = [float(x) for x in range(10, 31)] + [29, 28, 27, 30, 33, 36]
    frame = bars_frame(closes)
    got = [(s.action, s.trading_date) for s in run(create_strategy(CFG), frame)]
    assert [a for a, _ in got] == [Action.ENTER_LONG, Action.EXIT_LONG]
    assert got[0][1] == frame.trading_date[23]  # third down bar: RSI(2) = 12.5, close still above SMA(20)


def test_no_entry_below_trend():
    assert run(create_strategy(CFG), bars_frame([20, 18, 16, 14, 12, 10, 8, 6.0])) == []


def test_exits_when_trend_breaks():
    closes = [float(x) for x in range(10, 31)] + [29, 28, 27, 26, 25, 24, 23, 22, 21, 20, 19, 18]
    actions = [s.action for s in run(create_strategy({"name": "rsi_pullback", "params": {
        "trend": 20, "rsi_period": 2, "entry_rsi": 20, "exit_rsi": 99}}), bars_frame(closes))]
    assert actions == [Action.ENTER_LONG, Action.EXIT_LONG]


def test_incremental_rsi_matches_indicator():
    closes = list(100 + np.random.default_rng(1).normal(0, 2, 80).cumsum())
    frame = bars_frame(closes)
    strat = create_strategy(CFG)
    run(strat, frame)
    assert isinstance(strat, RsiPullback)
    assert strat._state[1].rsi == pytest.approx(float(rsi(frame.close, 2).iloc[-1]))


def test_no_signals_during_warmup():
    assert run(create_strategy({"name": "rsi_pullback", "params": {"trend": 50}}),
               bars_frame([5, 6, 7, 3, 9, 1, 8.0])) == []


def test_signals_are_causal_truncation_test():
    closes = list(100 + np.random.default_rng(5).normal(0.3, 3, 300).cumsum())
    frame = bars_frame(closes)
    cfg = {"name": "rsi_pullback", "params": {"trend": 20, "rsi_period": 2, "entry_rsi": 25, "exit_rsi": 75}}
    full = [(s.action, s.trading_date) for s in run(create_strategy(cfg), frame)]
    assert full
    for t in range(0, len(frame), 7):
        part = [(s.action, s.trading_date) for s in run(create_strategy(cfg), frame.iloc[: t + 1])]
        assert part == [x for x in full if x[1] <= frame.trading_date[t]]
