"""Positive vocabulary filter. Never transmit an original name, ID, number or reference verbatim by default."""

import re

# Preserve legal context without relying on exhaustive patterns for personal names,
# addresses or identifiers. Unknown spans collapse to a single constant.
TERMS = """
a an the of to for from is are was were be been and or under by with as on in not no
never may must shall has have had required requires missing pending provided
unavailable outstanding overdue filed paid unpaid expired expires valid invalid
approved granted refused rejected absent obtained received subject prior written
without only before after within breach breached default incomplete disputed
unverified conflict inconsistent mismatch exceeds shortfall represented confirmed
statement claims company management board shareholder shareholders meeting minutes
corporate structure governance incorporation articles memorandum resolution approvals
related party beneficial ownership annual return filing registered director directors
share shares capital equity preference allotment transfer certificates stamp duty
demat pledge encumbrance options dilution control rights consent preemption financing
debt security loan loans lender borrower principal interest amount secured charge
charges registry tracker satisfaction repayment due closed open covenant covenants
event events executed agreement terms release balance bank fema fdi investment
foreign downstream pricing valuation reporting remittance commercial contract
contracts termination notice liability exclusivity assignment change customer
supplier indemnity renewal condition precedent subsequent waiver regulatory licence
license licences competition clearance fire environmental approval factory permit
sectoral real estate land assets title property lease rent registration possession
deed tenancy use operational state law act statute section rule regulation
intellectual trademark patent copyright software ip third technology data protection
cyber cybersecurity privacy personal processing dpdp processor incident employment
labour employee employees wages contractor provident fund pf esic gratuity posh
payroll compliance tax gst assessment income credit contingent liabilities audit
litigation dispute disputes arbitration court claim insurance policy coverage premium
payout subrogation criminal civil proceedings drafting defined definition undefined
term reference numbering clause schedule annexure liquidation structuring research
spv lending nbfc avoidance restructuring unfiled overlap contradiction
representations representation says states shareholding capitalization leasehold
premises transferable statutory breaches renewed consents litigations outstandings
receivable defaults paid-up authorised issued indian deadline delayed insolvency
obligation penalty retention injunction litigated arbitrator encumbered debtors
compounding delinquent ratification repayments beneficiary voting convertible
restriction non-compliance governing lapsed waived deemed cancelled revoked
unauthorized settled sale renew prohibited deposits registrations collateral
permitted pledged active inactive proceeding lien policies execution stamping non-
payment disclosure unresolved securities released compulsory funding claimant
tribunal appeal loss unregistered unsigned debenture cancellation demand winding
deficiency void signed conveyance parties dividend unsecured holder unauthorised
incorporated guarantee guarantor penalties environment deduction contribution taxes
furnished failure failed payment order threatened delays terminated exposure
bankruptcy discrepancy exceeded unclear illegible absence source notified payable
"""
VOCABULARY = frozenset(TERMS.split())
TOKENS = re.compile(r"\S+")
REDACTED = "[REDACTED]"


def projection(text: str):
    """Return canonical words and their half-open character spans in the original."""
    tokens = []
    for match in TOKENS.finditer(text):
        token = match.group().strip(".,:;()[]").lower()
        if token.isascii() and token in VOCABULARY:
            tokens.append((token, match.start(), match.end()))
        elif tokens and tokens[-1][0] == REDACTED:
            tokens[-1] = (REDACTED, tokens[-1][1], match.end())
        else:
            tokens.append((REDACTED, match.start(), match.end()))
    return tokens


def mask(text: str) -> str:
    words = [word for word, _, _ in projection(text)]
    if not any(len(w) > 3 and w != REDACTED for w in words):
        return REDACTED
    return " ".join(words)


def locate(segment, quote):
    """Resolve an exact masked quotation to the stored segment, never fuzzy match."""
    if segment["status"] != "UNVERIFIED":
        raise ValueError("Unreadable citation")
    original = segment["text"]
    tokens = projection(original)
    canonical = " ".join(word for word, _, _ in tokens)
    pos = (" " + canonical + " ").find(" " + quote + " ")
    if pos < 0 or quote == REDACTED:
        raise ValueError("Unknown citation")
    first = canonical[:pos].count(" ")
    start, end = tokens[first][1], tokens[first + quote.count(" ")][2]
    if mask(original[start:end]) != quote:
        raise ValueError("Invalid quotation")
    return {"start": start, "end": end, "quote": quote}


def model_payload(segments):
    """Build temporary aliases. Do not pass through filenames, titles or metadata."""
    return [
        {
            "part": i,
            "illegible": part["status"] == "ILLEGIBLE",
            "text": mask(part["text"]) if part["status"] == "UNVERIFIED" else REDACTED,
        }
        for i, part in enumerate(segments, 1)
    ]
