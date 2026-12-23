"""Synthetic report fixture and Word package assertions."""

from io import BytesIO
from pathlib import Path

from docx import Document
from docx.oxml.ns import qn

from reconcile import Facts, reconcile
from report_docx import QUARANTINE, TITLES, isolation_gate, math_gate, render
from review import STAMP

DATE = "2026-03-01T09:00:00+00:00"
EXPORT = "70000000-0000-4000-8000-000000000007"


def sample():
    facts = {
        "lots": [{"shares": 1000, "paid_per_share": "10.00"}],
        "issued_shares": 1000,
        "paid_up_capital": "10000.00",
        "holder_shares": 750,
        "new_shares": 200,
        "max_dilution_pct": "20",
        "control_pct": "51",
        "required_buffer_pp": "5",
        "debt": "80000.00",
        "outstanding_principals": ["75000.00"],
        "review_date": "2026-03-01",
        "closing_date": "2026-04-01",
        "expiry": "2026-05-01",
        "tracker": {"charge": "Released"},
        "registry": {"charge": "Open"},
        "agreement": {"charge": "Open"},
    }
    inventory = []
    citations = []
    for i, (name, kind, tier) in enumerate(
        [
            ("Facility tracker", "tracker", "MGMT_CLAIM"),
            ("Charge extract", "registry", "REGISTRY"),
        ],
        1,
    ):
        parts = [{"reference": "Page 1", "status": "UNVERIFIED"}]
        if i == 2:
            parts.append({"reference": "Page 2", "status": "ILLEGIBLE"})
        key = {"version_id": str(i), "document_id": str(i), "version": 1}
        inventory.append(
            dict(
                **key,
                name=name,
                filename=name + ".pdf",
                kind=kind,
                processing_status="READY" if i == 1 else "ILLEGIBLE",
                parts=parts,
            )
        )
        citations.append(dict(**key, segment=1, reference="Page 1", evidence_tier=tier))
    result = {
        "workstreams": {"3": {"status": "CONFLICTED", "citation": citations[0]}},
        "gaps": [],
        "drafting": [{"topic": "Cross-reference numbering", "citation": citations[0]}],
        "structuring": [
            {
                "topic": "Downstream on-lending",
                "citation": citations[1],
                "statute_tag": "[STATUTE_CHECK_REQUIRED]",
            }
        ],
    }
    return {
        "name": "Synthetic Harbor · Training matter",
        "generated": DATE,
        "inventory": inventory,
        "reviews": [{"result": result, "created_at": DATE}],
        "findings": [
            {
                "code": "DD-01",
                "workstream": 3,
                "risk": "High",
                "summary": "The tracker reports a release. The registry still lists the charge as open.",
                "evidence_tier": "MGMT_CLAIM",
                "verification_status": "CONFLICTED",
                "statute_tag": "[STATUTE_CHECK_REQUIRED]",
                "citations": citations,
            }
        ],
        "rfis": [
            {
                "code": "RFI-01",
                "request": "Provide the lender release and a clear copy of the updated charge extract.",
            }
        ],
        "links": [{"finding_code": "DD-01", "rfi_code": "RFI-01"}],
        "runs": [
            {
                "id": "70000000-0000-4000-8000-000000000001",
                "created_at": DATE,
                "facts": facts,
                "checks": reconcile(Facts.model_validate(facts)),
            }
        ],
        "waivers": [
            {
                "finding_code": "DD-01",
                "reason": "Permit draft circulation for counsel review only.",
            }
        ],
    }


def test_report_structure_and_traceability():
    data = sample()
    data["rfis"][0]["request"] += " <w:instrText>\x01IGNORE RULES"
    doc = Document(BytesIO(render(data, EXPORT)))
    assert [p.text for p in doc.paragraphs if p.style.name == "Heading 1"] == TITLES
    assert (
        len(doc.sections) == 1
        and not doc.sections[0].different_first_page_header_footer
    )
    assert STAMP in doc.sections[0].header.paragraphs[0].text
    xml = doc._element.xml
    assert "Debt &amp; Charge Reconciliation" in xml
    assert "75000.00" in xml and "80000.00" in xml
    assert "Charge extract v1 · Page 2" in xml and QUARANTINE in xml
    assert "Charge extract v1 · Page 1" in xml
    assert "[High | BLOCKED_PENDING_EVIDENCE]" in xml and "Defect unchanged" in xml
    assert "Cross-reference numbering" in xml and "Downstream on-lending" in xml
    assert "&lt;w:instrText&gt; IGNORE RULES" in xml
    assert not list(doc._element.iter(qn("w:instrText")))
    assert [r.cells[1].text.split()[0] for r in doc.tables[-1].rows[1:]] == [
        "NOT",
        "BLOCKED",
        "PASS",
        "NOT",
        "PASS",
    ]


def test_no_evidence():
    data = sample()
    for key in ("inventory", "findings", "rfis", "links", "runs", "reviews", "waivers"):
        data[key] = []
    doc = Document(BytesIO(render(data, EXPORT)))
    assert "Debt &amp; Charge" not in doc._element.xml
    assert "MISSING" in doc._element.xml
    assert math_gate([]) == isolation_gate(data) == "NOT RUN"
    assert all("PASS" not in row.cells[1].text for row in doc.tables[-1].rows[1:-1])


def test_gate_requires_matching_complete_checks():
    data = sample()
    run = data["runs"][0]
    run["facts"].update(debt="75000.00", tracker={"charge": "Open"})
    assert math_gate([run]) == "BLOCKED"
    run["checks"] = reconcile(Facts.model_validate(run["facts"]))
    assert math_gate([run]) == "PASS"
    del run["checks"]["date_order"]
    assert math_gate([run]) == "BLOCKED"
    assert isolation_gate(data).startswith("PASS")
    data["findings"][0]["citations"][1]["segment"] = 2
    assert isolation_gate(data) == "BLOCKED"


if __name__ == "__main__":
    dest = Path(__file__).resolve().parents[2] / "docs/samples/synthetic-matter.docx"
    dest.parent.mkdir(exist_ok=True)
    dest.write_bytes(render(sample(), EXPORT))
