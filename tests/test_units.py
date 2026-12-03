import pytest

from app.planner import contracts, sales_data, sampling, tools


def test_sampling_is_reproducible_and_risk_weighted():
    pop = sales_data.filter_sales(sold_from="2026-11-01")
    a, wa = sampling.draw(pop, 6, seed=42)
    b, wb = sampling.draw(list(reversed(pop)), 6, seed=42)
    assert [r["policy_id"] for r in a] == [r["policy_id"] for r in b]
    assert wa == wb
    senior_ulip = {"age": 82, "product_type": "ULIP", "premium_inr": 600000, "rm_id": "RM-X"}
    young_mf = {"age": 40, "product_type": "MUTUAL_FUND", "premium_inr": 100000, "rm_id": "RM-X"}
    assert sampling.risk_weight(young_mf)[0] == 1.0
    assert sampling.risk_weight(senior_ulip)[0] == 9.0  # 4 x 1.5 x 1.5
    assert sampling.risk_weight(young_mf, {"RM-X": 0.5})[0] == 1.5


def test_draw_sample_respects_30_day_window_and_filters():
    out = tools.draw_sample(sample_size=50, min_age=60)
    assert out["excluded_outside_30_days"] == 6  # Aug-Oct demo sales are past the RBI 30-day window
    assert all(s["age"] >= 60 for s in out["selected"])
    again = tools.draw_sample(sample_size=50, min_age=60)
    assert again["seed"] == out["seed"] == 20261128
    assert [s["policy_id"] for s in again["selected"]] == [s["policy_id"] for s in out["selected"]]
    assert again["sample_id"] != out["sample_id"]


def test_contract_rejects_phone_numbers_and_unknown_outcomes():
    with pytest.raises(contracts.ContractError):
        contracts.normalise_call_result({"policy_id": "P1", "outcome": "CONFIRMED", "phone": "9999999999"})
    with pytest.raises(contracts.ContractError):
        contracts.normalise_call_result({"policy_id": "P1", "outcome": "DISPUTE"})
    ok = contracts.normalise_call_result({"policy_id": "P1", "outcome": "CONFIRMED", "tokens_in": 10.0,
                                          "latency_ms": [700.0]})
    assert ok["tokens_in"] == 10 and isinstance(ok["tokens_in"], int) and ok["latency_ms"] == [700]


def test_dispute_needs_both_checks():
    assert contracts.dispute_confirmed({"outcome": "POSSIBLE_DISPUTE", "post_call_check": {"agrees": True}})
    assert not contracts.dispute_confirmed({"outcome": "POSSIBLE_DISPUTE", "post_call_check": {"agrees": False}})
    assert not contracts.dispute_confirmed({"outcome": "POSSIBLE_DISPUTE"})


def test_query_sales_and_bad_product():
    out = tools.query_sales(product_type="ulip", sold_from="2026-11-21", sold_to="2026-11-28", min_age=60)
    assert out["count"] > 0 and set(out["by_product"]) == {"ULIP"}
    assert "error" in tools.query_sales(product_type="crypto")


def test_override_note_must_be_typed_by_the_officer():
    from types import SimpleNamespace as NS

    def ctx(*user_texts):
        events = [NS(author="user", content=NS(parts=[NS(text=t)])) for t in user_texts]
        events.append(NS(author="callback_planner", content=NS(parts=[NS(text="model said: customer is elderly")])))
        return NS(session=NS(events=events))

    said = ctx("Refund review.", "Because the RM pushed a guaranteed-return story to a 73 year old!")
    assert tools._typed_by_user(said, "because the RM pushed a guaranteed return story to a 73 year old")
    assert not tools._typed_by_user(said, "Customer at age 73 expressing uncertainty; needs a deeper look")
    assert not tools._typed_by_user(ctx("Refund review."), "Refund review.")  # too short to be a reason
    assert not tools._typed_by_user(said, "model said: customer is elderly")  # model text never counts


def test_agent_builds_with_tools():
    from app.planner.agent import root_agent
    names = {getattr(t, "name", None) or getattr(t, "__name__", "") for t in root_agent.tools}
    assert {"draw_sample", "start_campaign", "approve_case", "draft_report"} <= names
