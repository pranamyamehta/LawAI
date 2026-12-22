"""Deterministic comparisons of reviewer-supplied facts. No model dependency."""

import re
from datetime import date
from decimal import Context, Decimal, Inexact, localcontext
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints


def decimal_input(value):
    # Reject binary floating point before Pydantic can coerce it to Decimal.
    if type(value) not in (int, str, Decimal) or not re.fullmatch(
        r"[0-9]{1,36}(?:\.[0-9]{1,18})?", str(value)
    ):
        raise ValueError("Use a nonnegative decimal string or integer")
    return Decimal(value)


def iso_date(value):
    if type(value) is date:
        return value
    if not isinstance(value, str) or not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value
    ):
        raise ValueError("Use YYYY-MM-DD")
    return date.fromisoformat(value)


Money = Annotated[Decimal, BeforeValidator(decimal_input)]
Percent = Annotated[Money, Field(le=100)]
Count = Annotated[int, Field(strict=True, ge=0, le=10**24 - 1)]
Day = Annotated[date, BeforeValidator(iso_date)]
Key = Annotated[
    str, StringConstraints(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9_.-]+$")
]
Value = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=250, pattern=r"^[^\x00]*$")
]
Records = Annotated[dict[Key, Value | None], Field(max_length=500)]
BLOCKED = "BLOCKED_PENDING_EVIDENCE"
ABSENT = {
    "",
    "-",
    "—",
    "n/a",
    "unknown",
    "missing",
    "illegible",
    "not provided",
    "null",
}


class Inputs(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Lot(Inputs):
    shares: Count | None = None
    paid_per_share: Money | None = None


class Facts(Inputs):
    lots: list[Lot] | None = Field(default=None, max_length=1000)
    paid_up_capital: Money | None = None
    issued_shares: Count | None = None
    holder_shares: Count | None = None
    new_shares: Count | None = None
    max_dilution_pct: Percent | None = None
    control_pct: Percent | None = None
    required_buffer_pp: Percent | None = None
    debt: Money | None = None
    outstanding_principals: list[Money | None] | None = Field(
        default=None, max_length=1000
    )
    expiry: Day | None = None
    review_date: Day | None = None
    closing_date: Day | None = None
    tracker: Records | None = None
    registry: Records | None = None
    agreement: Records | None = None


def outcome(status, **details):
    return {
        "status": status,
        "gate": "CLEAR" if status == "PASS" else BLOCKED,
        **details,
    }


def compare(expected, actual):
    if expected is None or actual is None:
        return outcome("MISSING")
    return outcome(
        "PASS" if expected == actual else "CONFLICTED",
        expected=str(expected),
        actual=str(actual),
    )


def capital(facts, checks):
    lots = facts.lots
    complete = bool(lots) and all(l.shares is not None for l in lots)
    total = sum(l.shares for l in lots) if complete else None
    checks["share_count"] = compare(facts.issued_shares, total)
    paid = None
    if complete and all(l.paid_per_share is not None for l in lots):
        paid = sum(l.shares * l.paid_per_share for l in lots)
    checks["paid_up_capital"] = compare(facts.paid_up_capital, paid)

    checks["dilution"] = outcome("MISSING")
    checks["control_buffer"] = outcome("MISSING")
    issued, holder, new = facts.issued_shares, facts.holder_shares, facts.new_shares
    if issued is None:
        return
    if issued == 0 or (total is not None and total != issued):
        for key in ("dilution", "control_buffer"):
            checks[key] = outcome(
                "CONFLICTED", reason="Invalid or inconsistent base share count"
            )
        return
    if holder is not None and holder > issued:
        checks["control_buffer"] = outcome(
            "CONFLICTED", reason="Holding exceeds issued shares"
        )
    if new is None or total is None:
        return
    post = issued + new
    # Keep ratios exact, including repeating decimals. Compare by cross multiplication.
    if facts.max_dilution_pct is not None:
        checks["dilution"] = outcome(
            "PASS" if 100 * new <= facts.max_dilution_pct * post else "LIMIT_EXCEEDED",
            dilution_pct={"numerator": str(100 * new), "denominator": str(post)},
        )
    if (
        holder is not None
        and holder <= issued
        and facts.control_pct is not None
        and facts.required_buffer_pp is not None
    ):
        margin = 100 * holder - facts.control_pct * post
        checks["control_buffer"] = outcome(
            "PASS"
            if margin >= facts.required_buffer_pp * post
            else "INSUFFICIENT_BUFFER",
            buffer_pp={"numerator": str(margin), "denominator": str(post)},
        )


def reconcile(facts: Facts):
    # Maximum product has 60 integral and 18 fractional digits, plus 3 digits for summation.
    with localcontext(Context(prec=90, traps=[Inexact])):
        checks = {}
        capital(facts, checks)
        balances = facts.outstanding_principals
        principal = sum(balances) if balances and None not in balances else None
        checks["debt"] = compare(facts.debt, principal)
        review, closing = facts.review_date, facts.closing_date
        if not review or not closing:
            checks["date_order"] = outcome("MISSING")
        elif closing < review:
            checks["date_order"] = outcome(
                "CONFLICTED", reason="Closing precedes review"
            )
        else:
            checks["date_order"] = outcome("PASS")
        for name, day in [("expiry_at_review", review), ("expiry_at_closing", closing)]:
            if facts.expiry is None or day is None:
                checks[name] = outcome("MISSING")
            else:
                days = (facts.expiry - day).days
                checks[name] = outcome(
                    "EXPIRED" if days < 0 else "PASS", days_remaining=days
                )

        sources = {
            "tracker": facts.tracker or {},
            "registry": facts.registry or {},
            "agreement": facts.agreement or {},
        }
        keys = sorted(set().union(*sources.values()))
        if not keys:
            checks["reconciliation"] = outcome("MISSING")
        for key in keys:
            values = {name: records.get(key) for name, records in sources.items()}
            missing = [
                name
                for name, v in values.items()
                if v is None or v.casefold() in ABSENT
            ]
            present = {v for name, v in values.items() if name not in missing}
            status = (
                "CONFLICTED" if len(present) > 1 else "MISSING" if missing else "PASS"
            )
            checks["record." + key] = outcome(status, missing=missing, values=values)
        return checks
