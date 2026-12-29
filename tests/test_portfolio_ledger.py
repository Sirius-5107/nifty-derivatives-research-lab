from datetime import date, timedelta
from dataclasses import replace

import pytest

from nifty_derivatives.futures_ledger import Funding, LedgerCosts
from nifty_derivatives.portfolio_ledger import (
    ContractMark, PortfolioSession, PortfolioDecision, net_targets, portfolio_episode,
)


def fixture():
    first = date(2020, 1, 2)
    expiry = date(2020, 1, 30)
    sessions = tuple(PortfolioSession(
        first + timedelta(days=i), i,
        {"A": ContractMark("option", a, 10, expiry),
         "B": ContractMark("option", b, 10, expiry, 20),
         "F": ContractMark("futures", f, 5, expiry)}
    ) for i, (a, b, f) in enumerate([(10, 8, 100), (12, 7, 102), (15, 5, 99), (14, 9, 98)]))
    decisions = (
        PortfolioDecision(first, {"A": 2, "B": -1, "F": -1}),
        PortfolioDecision(first + timedelta(days=1), {"A": 1, "B": -1}),
    )
    return sessions, decisions


def run(sessions, decisions, **kwargs):
    return portfolio_episode(sessions, decisions, mark_proxy="synthetic", initial_cash=1000, **kwargs)


def test_hand_calculated_multi_leg_cash_and_net_pnl():
    sessions, decisions = fixture()
    result = run(sessions, decisions,
                 costs=LedgerCosts(option_fee_per_lot=1, futures_fee_per_lot=2),
                 funding=Funding(future_margin_fraction=.1, model_short_option_margin=True,
                                 enforce_free_cash=True))
    assert result.option_pnl == 30
    assert result.future_pnl == 15
    assert result.gross_pnl == 45
    assert result.fees == 10
    assert result.net_pnl == 35
    assert result.terminal_cash == 1035
    assert result.peak_margin == 71
    assert result.min_free_cash == 754
    assert result.timeline[0].positions == {}
    assert result.timeline[1].cash == 825
    assert result.timeline[1].equity == 995
    assert result.timeline[2].cash == 987
    assert result.timeline[2].equity == 1087
    assert result.timeline[-1].positions == {}
    assert result.timeline[-1].cash == result.timeline[-1].equity
    assert all(day.reconciliation_error == 0 for day in result.timeline)
    assert all(t.day > sessions[0].day for t in result.trades)


def test_net_targets_cancels_opposed_orders_before_costing():
    sessions, decisions = fixture()
    assert net_targets({"A": 2, "B": 1}, {"A": -2, "B": -2}) == {"B": -1}
    decisions = tuple(PortfolioDecision(d.as_of, net_targets({"A": 1}, {"A": -1})) for d in decisions)
    result = run(sessions, decisions, costs=LedgerCosts(option_fee_per_lot=10))
    assert result.trades == ()
    assert result.net_pnl == 0


def test_one_session_lag_terminal_liquidation_and_no_lookahead():
    sessions, decisions = fixture()
    result = run(sessions, decisions)
    first_trade = result.trades[0]
    assert first_trade.day == sessions[1].day
    assert first_trade.mark == 12
    assert len([t for t in result.trades if t.purpose == "terminal"]) == 2
    with pytest.raises(ValueError, match="preceding execution"):
        run(sessions, (replace(decisions[0], as_of=sessions[1].day), decisions[1]))
    with pytest.raises(ValueError, match="not observed on decision day"):
        run(sessions, (replace(decisions[0], targets={"unknown": 1}), decisions[1]))


def test_funding_and_scenario_margin_separate_from_equity():
    sessions, decisions = fixture()
    result = run(sessions, decisions, funding=Funding(credit_rate=.365, future_margin_fraction=.1,
                                                      model_short_option_margin=True))
    assert result.timeline[1].interest == 1
    assert result.timeline[1].margin == 71
    assert result.timeline[2].interest == pytest.approx(.831 - .071)
    assert result.funding_pnl == pytest.approx(sum(d.interest for d in result.timeline))
    assert result.net_pnl == pytest.approx(result.gross_pnl + result.funding_pnl)
    assert result.reconciliation_error == pytest.approx(0)


def test_rejects_calendar_missing_marks_changed_units_and_expiry():
    sessions, decisions = fixture()
    with pytest.raises(ValueError, match="Calendar gap"):
        run(sessions[:2] + (replace(sessions[2], session=8),) + sessions[3:], decisions)
    with pytest.raises(ValueError, match="Missing required"):
        run(sessions[:2] + (replace(sessions[2], marks={"B": sessions[2].marks["B"]}),) + sessions[3:], decisions)
    with pytest.raises(ValueError, match="amendment"):
        changed = dict(sessions[2].marks)
        changed["A"] = replace(changed["A"], lot_size=20)
        run(sessions[:2] + (replace(sessions[2], marks=changed),) + sessions[3:], decisions)
    expiry = sessions[-1].day
    amended = tuple(replace(s, marks={k: replace(m, expiry=expiry) for k, m in s.marks.items()}) for s in sessions)
    with pytest.raises(ValueError, match="exit before expiry"):
        run(amended, decisions)


def test_rejects_invalid_lots_cost_or_unsupported_margin():
    sessions, decisions = fixture()
    with pytest.raises(ValueError, match="integer lots"):
        PortfolioDecision(sessions[0].day, {"A": 0.5})
    with pytest.raises(ValueError, match="integer lots"):
        PortfolioDecision(sessions[0].day, {"A": True})
    with pytest.raises(ValueError, match="short-option margin"):
        run(sessions, decisions, funding=Funding(enforce_free_cash=True))
    with pytest.raises(ValueError, match="Insufficient modeled"):
        portfolio_episode(sessions, decisions, mark_proxy="synthetic", initial_cash=0,
                          funding=Funding(enforce_free_cash=True, model_short_option_margin=True,
                                          future_margin_fraction=.1))
    with pytest.raises(ValueError, match="Missing short-option"):
        amended = tuple(replace(s, marks={**s.marks, "B": replace(s.marks["B"], short_option_margin_per_lot=None)})
                        for s in sessions)
        run(amended, decisions, funding=Funding(model_short_option_margin=True))


def test_slippage_and_credit_debit():
    sessions, decisions = fixture()
    result = portfolio_episode(sessions, decisions, mark_proxy="synthetic", initial_cash=0,
                               costs=LedgerCosts(option_slippage_bps=100, futures_slippage_bps=100),
                               funding=Funding(debit_rate=.365))
    assert result.slippage == pytest.approx(result.turnover / 100)
    assert result.timeline[2].interest < 0
    assert result.net_pnl == pytest.approx(result.gross_pnl + result.funding_pnl - result.slippage)
    assert result.reconciliation_error == pytest.approx(0)
