from decimal import localcontext

import pytest
from pydantic import ValidationError

from reconcile import BLOCKED, Facts, reconcile

BASE = {
    "lots": [
        {"shares": 60, "paid_per_share": "0.10"},
        {"shares": 20, "paid_per_share": "0.05"},
    ],
    "issued_shares": 80,
    "paid_up_capital": "7.00",
    "holder_shares": 60,
    "new_shares": 20,
    "max_dilution_pct": "20",
    "control_pct": "51",
    "required_buffer_pp": "9",
    "debt": "0.30",
    "outstanding_principals": ["0.1", "0.2"],
    "review_date": "2024-02-28",
    "closing_date": "2024-02-29",
    "expiry": "2024-02-29",
    "tracker": {"charge": "open"},
    "registry": {"charge": "open"},
    "agreement": {"charge": "open"},
}


def check(**changes):
    return reconcile(Facts.model_validate(BASE | changes))


def test_exact_thresholds():
    results = check()
    assert all(r["status"] == "PASS" for r in results.values())
    assert results["expiry_at_closing"]["days_remaining"] == 0
    assert results["paid_up_capital"]["actual"] == "7.00"
    assert results["control_buffer"]["buffer_pp"] == {
        "numerator": "900",
        "denominator": "100",
    }


def test_decimal_context_does_not_change_result():
    with localcontext() as ctx:
        ctx.prec = 3
        results = check(
            lots=[
                {"shares": 2, "paid_per_share": "123456789012345678.000000000000000001"}
            ],
            paid_up_capital="246913578024691356.000000000000000002",
            issued_shares=2,
            new_shares=1,
            holder_shares=2,
            max_dilution_pct="33.333333333333333333",
            control_pct="66.666666666666666666",
            required_buffer_pp="0.000000000000000001",
        )
    assert results["paid_up_capital"]["status"] == "PASS"
    assert results["dilution"]["status"] == "LIMIT_EXCEEDED"
    assert results["control_buffer"]["status"] == "INSUFFICIENT_BUFFER"


def test_zero_is_distinct_from_missing():
    assert check(debt="0", outstanding_principals=[0])["debt"]["status"] == "PASS"
    assert check(new_shares=0, max_dilution_pct=0)["dilution"]["status"] == "PASS"
    assert check(issued_shares=0, lots=[{"shares": 0}])["dilution"]["gate"] == BLOCKED
    assert check(holder_shares=81)["control_buffer"]["status"] == "CONFLICTED"


@pytest.mark.parametrize(
    ("field", "key"),
    [
        ("paid_up_capital", "paid_up_capital"),
        ("issued_shares", "share_count"),
        ("lots", "paid_up_capital"),
        ("new_shares", "dilution"),
        ("holder_shares", "control_buffer"),
        ("max_dilution_pct", "dilution"),
        ("control_pct", "control_buffer"),
        ("required_buffer_pp", "control_buffer"),
        ("debt", "debt"),
        ("outstanding_principals", "debt"),
        ("expiry", "expiry_at_review"),
        ("review_date", "expiry_at_review"),
        ("closing_date", "expiry_at_closing"),
        ("tracker", "record.charge"),
        ("registry", "record.charge"),
        ("agreement", "record.charge"),
    ],
)
def test_missing_field(field, key):
    result = check(**{field: None})[key]
    assert result["status"] == "MISSING" and result["gate"] == BLOCKED


def test_partial_evidence():
    assert all(r["status"] == "MISSING" for r in reconcile(Facts()).values())
    for amounts in ([], ["0.30", None]):
        assert check(outstanding_principals=amounts)["debt"]["status"] == "MISSING"
    for lots in ([], [{}], [{"shares": 80}]):
        assert check(lots=lots)["paid_up_capital"]["status"] == "MISSING"
    results = check(
        tracker={"charge": "   "}, registry={"charge": "closed", "lien": "open"}
    )
    assert results["record.charge"]["missing"] == ["tracker"]
    assert results["record.charge"]["status"] == "CONFLICTED"
    assert results["record.lien"]["status"] == "MISSING"


def test_contradictions_and_expiry():
    results = check(
        issued_shares=79,
        paid_up_capital="7.01",
        debt="0.300000000000000001",
        expiry="2024-02-28",
        tracker={"charge": "closed"},
    )
    for key in ("share_count", "paid_up_capital", "debt", "record.charge"):
        assert (
            results[key]["status"] == "CONFLICTED" and results[key]["gate"] == BLOCKED
        )
    assert results["expiry_at_review"]["status"] == "PASS"
    assert results["expiry_at_closing"]["status"] == "EXPIRED"
    assert check(review_date="2024-03-01")["date_order"]["status"] == "CONFLICTED"
    assert check(expiry="2024-02-27")["expiry_at_review"]["gate"] == BLOCKED


@pytest.mark.parametrize(
    "data",
    [
        {"debt": 0.1},
        {"debt": True},
        {"debt": "NaN"},
        {"debt": "1e20"},
        {"outstanding_principals": ["-1"]},
        {"max_dilution_pct": "100.00001"},
        {"holder_shares": 1.5},
        {"issued_shares": -1},
        {"expiry": "2025-02-29"},
        {"expiry": 0},
        {"role": "partner"},
    ],
)
def test_bad_inputs(data):
    with pytest.raises(ValidationError):
        Facts.model_validate(data)


@pytest.mark.parametrize(
    "placeholder", ["", "  ", "MISSING", "Illegible", "n/a", "unknown", None]
)
def test_matching_absences_are_not_matches(placeholder):
    record = {"charge": placeholder}
    result = check(tracker=record, registry=record, agreement=record)["record.charge"]
    assert result["status"] == "MISSING" and result["gate"] == BLOCKED
