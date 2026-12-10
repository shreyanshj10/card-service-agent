from datetime import date

import pytest

from card_agent.domain.text import add_months, inr, numbers_in
from card_agent.policy_checks import fees, interest, limit_increase


@pytest.fixture
def review(accounts, settings):
    return lambda customer, as_of=settings.as_of_date, **changes: limit_increase.run(
        accounts[customer] | changes, as_of
    )


@pytest.mark.parametrize(
    ("customer", "codes", "document"),
    [
        ("CUST-2003", ("AA04",), "POL-SVC-005"),
        ("CUST-2001", ("AA05",), "POL-CRD-001"),
        ("CUST-2008", ("AA06",), "POL-KYC-008"),
        ("CUST-2006", (), "POL-CON-004"),
    ],
)
def test_seeded_declines(review, customer, codes, document):
    result = review(customer)
    assert (result.decision, result.reason_codes) == ("decline", codes)
    assert document in result.policy_refs


def test_vulnerable_flag_is_not_revealed(review):
    summary = review("CUST-2006").summary.lower()
    assert "vulnerab" not in summary and "flag" not in summary


def test_six_month_bar_ends_on_the_exact_date(review):
    assert review("CUST-2001", date(2026, 12, 18)).decision == "decline"
    assert review("CUST-2001", date(2026, 12, 19)).decision == "refer"


def test_several_grounds_are_all_reported(review):
    result = review("CUST-2001", open_dispute=True)
    assert result.reason_codes == ("AA04", "AA05")


def test_kyc_grace_period(review):
    changes = {"kyc_last_done": "2024-06-01"}  # high risk, so due 2026-06-01
    assert review("CUST-2008", date(2026, 8, 30), **changes).decision == "refer"
    assert review("CUST-2008", date(2026, 8, 31), **changes).decision == "decline"


def test_thin_file_is_capped_and_referred(review):
    result = review("CUST-2005")
    assert result.decision == "refer"
    assert "₹1,50,000" in result.summary and "30%" in result.summary


def test_low_internal_score_is_noted_for_staff_only(review):
    result = review("CUST-2004")
    assert result.decision == "refer"
    assert "score" not in result.summary.lower()
    assert any("score" in note for note in result.staff_notes)


def test_annual_fee_waiver(accounts, settings):
    short = fees.annual_fee(accounts["CUST-2000"], settings.as_of_date)
    assert short.decision == "not_met"
    assert {162_000, 400_000, 238_000} <= numbers_in(short.summary)
    assert fees.annual_fee(accounts["CUST-2002"], settings.as_of_date).decision == "met"


@pytest.mark.parametrize(("balance", "fee"), [(10_000, 500), (10_001, 1_000)])
def test_late_fee_boundary(accounts, settings, balance, fee):
    account = accounts["CUST-2000"] | {"statement_balance": balance}
    assert fee in numbers_in(fees.late_payment(account, settings.as_of_date).summary)


@pytest.mark.parametrize(
    ("customer", "rate", "amount"),
    [("CUST-2001", 3.1, 1_891), ("CUST-2004", 3.4, 143)],  # Signature, Classic
)
def test_monthly_interest_uses_the_rate_of_the_customers_own_card(
    accounts, settings, customer, rate, amount
):
    result = interest.monthly_interest(accounts[customer], settings.as_of_date)
    assert {rate, amount} <= numbers_in(result.summary)


def test_number_formats_compare_equal():
    assert numbers_in("3 lakh") == numbers_in("₹3,00,000") == numbers_in("300000.") == {300_000}
    assert numbers_in("1.25x and 3.5%") == {1.25, 3.5}
    assert numbers_in("POL-CRD-001") == set()


def test_rupees_and_months():
    assert [inr(v) for v in (500, 1000, 120000, 12345678)] == [
        "₹500", "₹1,000", "₹1,20,000", "₹1,23,45,678",
    ]  # fmt: skip
    assert add_months(date(2026, 8, 31), 6) == date(2027, 2, 28)
