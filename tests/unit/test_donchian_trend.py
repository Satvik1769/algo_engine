import numpy as np
import pytest
from _harness import bars_frame, run

from algo_engine.strategy import Action, ParamError, create_strategy

CFG = {"name": "donchian_trend", "params": {"entry_n": 5, "exit_n": 3, "trend": 4}}


def test_registered_with_defaults():
    assert create_strategy({"name": "donchian_trend"}).params.as_dict() == {"entry_n": 100, "exit_n": 50, "trend": 200}


@pytest.mark.parametrize("params", [{"entry_n": 1}, {"trend": 1}, {"entry_n": 10, "exit_n": 20}, {"exit_n": 2.5}])
def test_invalid_params_rejected(params):
    with pytest.raises(ParamError):
        create_strategy({"name": "donchian_trend", "params": params})


def test_enters_on_breakout_and_exits_on_channel_break():
    closes = [10, 10, 10, 10, 10, 10, 12, 13, 14, 13, 12, 11, 9.0]
    frame = bars_frame(closes)
    got = [(s.action, s.trading_date) for s in run(create_strategy(CFG), frame)]
    assert got == [(Action.ENTER_LONG, frame.trading_date[6]), (Action.EXIT_LONG, frame.trading_date[10])]


def test_no_signals_during_warmup():
    assert run(create_strategy({"name": "donchian_trend", "params": {"entry_n": 50, "exit_n": 20, "trend": 50}}),
               bars_frame([1, 2, 3, 4, 5, 6, 7.0])) == []


def test_no_entry_in_downtrend():
    assert run(create_strategy(CFG), bars_frame([20, 19, 18, 17, 16, 15, 14, 13, 12, 11.0])) == []


def test_signals_are_causal_truncation_test():
    closes = list(100 + np.random.default_rng(7).normal(0.4, 3, 300).cumsum())
    frame = bars_frame(closes)
    cfg = {"name": "donchian_trend", "params": {"entry_n": 20, "exit_n": 10, "trend": 30}}
    full = [(s.action, s.trading_date) for s in run(create_strategy(cfg), frame)]
    assert full
    for t in range(0, len(frame), 7):
        part = [(s.action, s.trading_date) for s in run(create_strategy(cfg), frame.iloc[: t + 1])]
        assert part == [x for x in full if x[1] <= frame.trading_date[t]]
