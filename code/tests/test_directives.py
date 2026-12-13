from decimal import Decimal

import pytest

from campaign_agent.directives import DirectiveError, coverage, match_sentence, read_case
from campaign_agent.io_dataset import case_view


def test_every_trigger_sentence_is_matched_or_queued(ds):
    cov = coverage(ds)
    assert cov["matched"] + cov["queued"] == cov["triggered"]
    assert cov["matched"] > 1300


def test_round_trip_rebuilds_every_matched_sentence(ds):
    from campaign_agent.directives import read_text
    for r in ds.requests:
        for m in read_text(r.question, "question", r.case_id).matches:
            assert m.render() == m.sentence


def test_round_trip_mismatch_raises(monkeypatch):
    from campaign_agent import directives
    tpl = directives.Template("probe", "info", "Pay {usd} now.", "question")
    monkeypatch.setitem(directives._COMPILED, "question", ((tpl, tpl.regex()),))
    with pytest.raises(DirectiveError, match="T-2"):
        match_sentence("Pay $1,000 now.", "question")
    plain = match_sentence("Pay $1000 now.", "question")
    assert plain is not None and plain.values == (Decimal("1000"),)


def test_typed_fields_keep_their_exact_text():
    m = match_sentence("Contribution is $9.20 per qualifying order, after merchandise and fulfillment costs and before the per-order incentive.", "limit")
    assert m is not None and str(m.values[0]) == "9.20" and m.render() == m.sentence


def test_directives_parse_dated_terms_and_eligibility_applies_the_cutoff(ds):
    from datetime import date
    from campaign_agent.eligibility import effective_terms
    v = case_view(ds, "case_82")
    d = read_case(v)
    assert d.shared_cap_amounts == ((date(2026, 9, 29), Decimal("133")), (date(2026, 10, 5), Decimal("110")))
    assert effective_terms(d, v.request.as_of).shared_cap == (frozenset({"ad_135", "ad_136"}), Decimal("110"))
    assert effective_terms(d, date(2026, 10, 1)).shared_cap == (frozenset({"ad_135", "ad_136"}), Decimal("133"))


def test_contribution_directive_carries_incentive_source(ds):
    from campaign_agent.eligibility import effective_terms
    v = case_view(ds, "case_59")
    d = read_case(v)
    assert effective_terms(d, v.request.as_of).contribution == {"ad_101": Decimal("9.20"), "ad_102": Decimal("6.30")}
    assert v.request.incentive_cost_usd == 0.55


def test_directives_module_has_no_decision_logic():
    import ast
    import inspect
    from campaign_agent import directives
    tree = ast.parse(inspect.getsource(directives))
    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    imports = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert not names & {"as_of", "solve", "fundable", "meets_limit", "scope_cap", "ad_cap", "objective_rank", "pair_metrics", "budget_usd"}
    assert not imports & {"campaign_agent.solver", "campaign_agent.eligibility", "campaign_agent.metrics"}


def test_case_637_price_parses_as_a_dollar_amount(ds):
    d = read_case(case_view(ds, "case_637"))
    assert d.test_price_per_arm == Decimal("25")
