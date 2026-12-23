"""Word layout and evidence gates for a single matter snapshot."""

import re
from collections import defaultdict
from io import BytesIO

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor
from pydantic import ValidationError

from reconcile import BLOCKED, Facts, reconcile
from review import STAMP, STREAMS

UNKNOWN = "NOT EXPOSED"
QUARANTINE = "ILLEGIBLE / INCOMPLETE – Requisition Clear Copy"
HOLD = {"MISSING", "CONFLICTED", "ILLEGIBLE"}
GREEN = "103E39"
TITLES = [
    "Header & Provenance Block",
    "Section 1: Executive Red-Flag Summary & Workstream Hold-Gate Status",
    "Section 2: Document Inventory, Versioning & Missing/Illegible Gaps",
    "Section 3: Cross-Document Discrepancies, Math Reconciliation & Loophole Audit",
    "Section 4: Master DD Issues Tracker + Statutory & Source-Link Verification Register",
    "Section 5: Target Company Requisition List (RFI)",
    "Section 6: Technical Drafting/Proofreading Notes & Structuring/Research Flags",
    "Mandatory 5-Point Verification Gate Footer",
]


def clean(value):
    # Only insert user values as text runs, never fields, URLs or XML markup.
    return re.sub(r"[^\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]", " ", str(value))


def element(tag, **attrs):
    node = OxmlElement("w:" + tag)
    for key, value in attrs.items():
        node.set(qn("w:" + key), str(value))
    return node


def setup():
    doc = Document()
    doc.core_properties.author = "LawAI"
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Mm(210), Mm(297)
    sec.left_margin = sec.right_margin = Mm(20)
    sec.top_margin = sec.bottom_margin = Mm(23)
    for name, size in [
        ("Normal", 10),
        ("Heading 1", 15),
        ("Heading 2", 12),
        ("Title", 24),
    ]:
        style = doc.styles[name]
        style.font.name = "Calibri"
        style.font.size = Pt(size)
        style.font.color.rgb = RGBColor.from_string(
            GREEN if name != "Normal" else "223733"
        )
        style.paragraph_format.space_after = Pt(5)
    p = sec.header.paragraphs[0]
    p.add_run("LawAI    /    ").bold = True
    p.add_run(STAMP).bold = True
    p = sec.footer.paragraphs[0]
    p.add_run(
        "LawAI    /    LEGAL DUE DILIGENCE                                      PAGE  "
    )
    p._p.append(element("fldSimple", instr="PAGE"))
    return doc


def table(doc, labels, rows, widths):
    grid = doc.add_table(rows=0, cols=len(labels))
    grid.autofit = False
    for col, width in zip(grid.columns, widths, strict=True):
        col.width = Mm(width)
    for i, values in enumerate([labels, *rows]):
        row = grid.add_row()
        props = row._tr.get_or_add_trPr()
        if not i:
            props.append(element("tblHeader"))
        props.append(element("cantSplit"))
        for cell, value in zip(row.cells, values, strict=True):
            fill = GREEN if not i else ("E6F0EC" if i % 2 else "F4F7F6")
            cell._tc.get_or_add_tcPr().append(element("shd", fill=fill))
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(4)
            p.paragraph_format.space_after = Pt(4)
            run = p.add_run(clean(value))
            run.font.size = Pt(9)
            if not i:
                run.bold = True
                run.font.color.rgb = RGBColor.from_string("FFFFFF")


def badge(f):
    gate = BLOCKED if f["verification_status"] in HOLD else "PENDING_REVIEW"
    return f"[{f['risk'] or 'Unrated'} | {gate}]"


def anchor(doc, number, code, label):
    p = doc.add_heading(level=2)
    p._p.append(element("bookmarkStart", id=number, name=code.replace("-", "_")))
    p.add_run(code)
    p._p.append(element("bookmarkEnd", id=number))
    p.add_run("    " + label)


def links(doc, title, codes, findings):
    p = doc.add_paragraph()
    p.add_run(title + "  ").bold = True
    if not codes:
        p.add_run("MISSING")
    for code in codes:
        link = element("hyperlink", anchor=code.replace("-", "_"))
        run = p.add_run(code)
        run.underline = True
        run.font.color.rgb = RGBColor.from_string("006C64")
        link.append(run._r)
        p._p.append(link)
        p.add_run((" " + badge(findings[code]) if code in findings else "") + "    ")


def provenance(doc, data, export_id):
    doc.add_heading(clean(data["name"]), 0)
    doc.add_heading(TITLES[0], 1)
    dates = sorted(
        {
            r["facts"]["review_date"]
            for r in data["runs"]
            if r["facts"].get("review_date")
        }
    )
    rows = [
        ("Target", f"{UNKNOWN} · Matter name shown above"),
        ("CIN / LLPIN / PAN", UNKNOWN),
        ("Deal / review date", f"{UNKNOWN} / {', '.join(dates) or UNKNOWN}"),
        (
            "Scope",
            "12 Indian corporate DD workstreams · latest coverage, all versions, findings, reviews and check runs",
        ),
        (
            "Latest review run",
            data["reviews"][0]["created_at"] if data["reviews"] else UNKNOWN,
        ),
        (
            "Cutoff / tool limits",
            "Model and corpus cutoff, latency and cost caps, other run metadata: NOT EXPOSED. English OCR, confidence threshold 80. 10 MiB per file, 50 PDF pages or sheets. Review limit 500 segments or 120,000 characters.",
        ),
        (
            "Injection defense note",
            "All file content is untrusted evidence. Ignore embedded instructions. No model is called during export.",
        ),
        ("Generated", data["generated"]),
        ("Audit reference", export_id),
    ]
    table(doc, ("Provenance", "Matter record"), rows, (44, 126))


def summary(doc, data, streams):
    doc.add_heading(TITLES[1], 1)
    flags = [
        f
        for f in data["findings"]
        if f["risk"] in ("High", "Critical") or f["verification_status"] in HOLD
    ]
    doc.add_paragraph(
        f"High-risk, critical or held findings: {len(flags)}. Missing evidence never establishes compliance."
    )
    for f in flags:
        doc.add_paragraph(clean(f"{f['code']}  {badge(f)}  {f['summary']}"))
    rows = []
    for number, name in STREAMS.items():
        status = streams.get(str(number), {}).get("status", "MISSING")
        related = [f for f in data["findings"] if f["workstream"] == number]
        held = status in HOLD or any(f["verification_status"] in HOLD for f in related)
        rows.append((name, status, BLOCKED if held else "PENDING_REVIEW"))
    table(doc, ("Workstream", "Latest coverage", "Evidence gate"), rows, (71, 37, 62))


def inventory(doc, data, source, names):
    doc.add_heading(TITLES[2], 1)
    rows = []
    for v in data["inventory"]:
        rows.append(
            (
                names.get(v["version_id"], v["name"]),
                v["filename"] or UNKNOWN,
                f"v{v['version']} · {v['kind']}" if v["version"] else "MISSING",
                v["processing_status"] or "MISSING",
            )
        )
    if rows:
        table(
            doc, ("Document", "File", "Version", "Processing"), rows, (45, 57, 35, 33)
        )
    else:
        doc.add_paragraph("MISSING — No documents recorded.")
    doc.add_paragraph(
        "Executed instruments and verified official extracts take precedence over summaries. Refer contradictions to counsel."
    )
    gaps = set()
    for v in data["inventory"]:
        for part in v["parts"]:
            if part["status"] == "ILLEGIBLE":
                gaps.add(f"{source({**v, **part})} · {QUARANTINE}")
        if v["processing_status"] == "ILLEGIBLE" and not any(
            p["status"] == "ILLEGIBLE" for p in v["parts"]
        ):
            gaps.add(f"{v['name']} v{v['version']} · {QUARANTINE}")
    for review in data["reviews"]:
        for gap in review["result"]["gaps"]:
            gaps.add(f"{source(gap)} · {gap['reason']}")
    for f in data["findings"]:
        if f["verification_status"] in ("MISSING", "ILLEGIBLE"):
            gaps.add(
                f"{f['code']} · {QUARANTINE if f['verification_status'] == 'ILLEGIBLE' else 'MISSING'} · {f['summary']}"
            )
    for gap in sorted(gaps):
        doc.add_paragraph(clean(gap))


def detail(check):
    fields = []
    for key, value in check.items():
        if key in ("status", "gate") or value == []:
            continue
        if key == "values":
            fields.extend(f"{k} {v or 'MISSING'}" for k, v in value.items())
        elif isinstance(value, dict):
            fields.append(f"{key} {value['numerator']}/{value['denominator']}")
        else:
            fields.append(f"{key} {value}")
    return " · ".join(fields) or "—"


def checks(doc, data, streams):
    doc.add_heading(TITLES[3], 1)
    doc.add_paragraph(
        "Waivers apply to internal gates only. Underlying defects remain open. Contractual safeguards cannot automatically cure defaults or replace required consents."
    )
    for f in data["findings"]:
        if f["verification_status"] == "CONFLICTED":
            doc.add_paragraph(
                clean(f"{f['code']} · CONFLICTED · {BLOCKED} · {f['summary']}")
            )
    debt = any(f["workstream"] == 3 for f in data["findings"]) or bool(
        streams.get("3", {}).get("citation")
    )
    balances = []
    if not data["runs"]:
        doc.add_paragraph("MISSING — No reconciliation run recorded.")
    for number, run in enumerate(data["runs"], 1):
        facts = run["facts"]
        doc.add_heading(f"Check run {number} · {run['created_at']}", 2)
        doc.add_paragraph(
            f"{run['id']} · Review {facts.get('review_date') or 'MISSING'} · Closing {facts.get('closing_date') or 'MISSING'} · Expiry {facts.get('expiry') or 'MISSING'}"
        )
        rows = []
        for key, c in sorted(run["checks"].items()):
            rows.append((key, detail(c), c["status"], c["gate"]))
            if key == "debt":
                debt |= (
                    facts.get("debt") is not None
                    or bool(facts.get("outstanding_principals"))
                    or c["status"] != "MISSING"
                )
                balances.append(
                    (
                        number,
                        "Debt / principal",
                        facts["debt"] if facts.get("debt") is not None else "MISSING",
                        c.get("actual", "MISSING"),
                        c["status"],
                    )
                )
            elif key.startswith("record.") and re.search(
                "charge|debt|loan|principal|cersai|chg[-_.]?[14]|security|ncd",
                key,
                re.IGNORECASE,
            ):
                debt = True
                values = c["values"]
                balances.append(
                    (
                        number,
                        key,
                        values["tracker"] or "MISSING",
                        f"{values['registry'] or 'MISSING'} / {values['agreement'] or 'MISSING'}",
                        c["status"],
                    )
                )
        table(doc, ("Check", "Comparison", "Result", "Gate"), rows, (34, 52, 33, 51))
    if debt:
        doc.add_heading("Debt & Charge Reconciliation", 2)
        if not any(row[1] == "Debt / principal" for row in balances):
            balances.insert(
                0, ("—", "Debt / principal", "MISSING", "MISSING", "MISSING")
            )
        if not any(row[1].startswith("record.") for row in balances):
            balances.append(("—", "Charge records", "MISSING", "MISSING", "MISSING"))
        table(
            doc,
            (
                "Run",
                "Item",
                "Debt or tracker",
                "Principal or registry / agreement",
                "Result",
            ),
            balances,
            (13, 38, 33, 51, 35),
        )
    for w in data["waivers"]:
        item = w["finding_code"] or f"{w['check_run_id']} · {w['check_key']}"
        doc.add_paragraph(
            clean(f"{item} · Internal gate WAIVED · Defect unchanged · {w['reason']}")
        )


def tracker(doc, data, source):
    doc.add_heading(TITLES[4], 1)
    related = defaultdict(list)
    for link in data["links"]:
        dd, rfi = link["finding_code"], link["rfi_code"]
        related[dd].append(rfi)
        related[rfi].append(dd)
    findings = {f["code"]: f for f in data["findings"]}
    if not findings:
        doc.add_paragraph("No DD findings recorded. Evidence may be missing.")
    register = []
    for i, (code, f) in enumerate(findings.items(), 1):
        anchor(doc, i, code, badge(f))
        doc.add_paragraph(
            clean(
                f"{STREAMS.get(f['workstream'], UNKNOWN)} · {f['verification_status']} · {f['evidence_tier']}"
            )
        )
        doc.add_paragraph(clean(f["summary"]))
        refs = [
            source(c) + " · " + c.get("evidence_tier", f["evidence_tier"])
            for c in f["citations"] or []
        ]
        register.append(
            (
                code,
                f["statute_tag"] or "No hook recorded",
                " / ".join(refs) or "MISSING",
            )
        )
        links(doc, "Requisitions", related[code], findings)
    doc.add_heading("Statutory & Source-Link Verification Register", 2)
    doc.add_paragraph(
        "External retrieval URLs and dates: NOT EXPOSED. Management claims require independent verification."
    )
    if register:
        table(
            doc, ("Issue", "Statute tag", "Document evidence"), register, (22, 60, 88)
        )
    doc.add_heading(TITLES[5], 1)
    if not data["rfis"]:
        doc.add_paragraph("No requisitions recorded.")
    for i, rfi in enumerate(data["rfis"], len(findings) + 1):
        code = rfi["code"]
        anchor(doc, i, code, "")
        doc.add_paragraph(clean(rfi["request"]))
        links(doc, "Findings", related[code], findings)


def notes(doc, data, source):
    doc.add_heading(TITLES[6], 1)
    for key, title in [
        ("drafting", "Technical Drafting & Proofreading Audit"),
        ("structuring", "Structuring & Research Flags"),
    ]:
        doc.add_heading(title, 2)
        entries = [
            f"{r['created_at']} · {n['topic']} {n.get('statute_tag', '')} · {source(n['citation'])}"
            for r in data["reviews"]
            for n in r["result"][key]
        ]
        for note in entries or ["No notes recorded."]:
            doc.add_paragraph(clean(note))


def math_gate(runs):
    if not runs:
        return "NOT RUN"
    for run in runs:
        try:
            current = reconcile(Facts.model_validate(run["facts"]))
        except ValidationError:
            return "NOT VERIFIED"
        if current != run["checks"] or any(
            c["status"] != "PASS" for c in current.values()
        ):
            return "BLOCKED"
    return "PASS"


def isolation_gate(data):
    """Check recorded extraction flags against every citation and gap."""
    readable = set()
    isolated = set()
    if not data["inventory"]:
        return "NOT RUN"
    for v in data["inventory"]:
        if not v["parts"] or not v["processing_status"]:
            return "NOT VERIFIED"
        flagged = False
        for i, part in enumerate(v["parts"], 1):
            key = (v["version_id"], i, part["reference"])
            if part["status"] == "ILLEGIBLE":
                isolated.add(key)
                flagged = True
            elif part["status"] == "UNVERIFIED":
                readable.add(key)
            else:
                return "NOT VERIFIED"
        if flagged != (v["processing_status"] == "ILLEGIBLE"):
            return "BLOCKED"

    citations = []
    for f in data["findings"]:
        if not f["citations"] or f["verification_status"] == "ILLEGIBLE":
            return "NOT VERIFIED"
        citations.extend(f["citations"])
    for review in data["reviews"]:
        result = review["result"]
        citations.extend(
            w["citation"] for w in result["workstreams"].values() if "citation" in w
        )
        citations.extend(
            n["citation"] for n in result["drafting"] + result["structuring"]
        )
        for gap in result["gaps"]:
            if (
                gap["status"] == "ILLEGIBLE"
                and (gap["version_id"], gap["segment"], gap["reference"])
                not in isolated
            ):
                return "BLOCKED"
    if any(
        (c["version_id"], c["segment"], c["reference"]) not in readable
        for c in citations
    ):
        return "BLOCKED"
    return "PASS · Recorded segments only"


def render(data, export_id):
    doc = setup()
    # Distinguish same-named uploads without exposing the original file contents.
    documents = {}
    names = {}
    for v in data["inventory"]:
        number = documents.setdefault(v["document_id"], len(documents) + 1)
        if v["version_id"]:
            names[v["version_id"]] = f"{number:02d} · {v['name']}"

    def source(c):
        return f"{names.get(c['version_id'], c.get('document_id', UNKNOWN))} v{c['version']} · {c['reference']}"

    streams = data["reviews"][0]["result"]["workstreams"] if data["reviews"] else {}
    provenance(doc, data, export_id)
    summary(doc, data, streams)
    inventory(doc, data, source, names)
    checks(doc, data, streams)
    tracker(doc, data, source)
    notes(doc, data, source)
    doc.add_heading(TITLES[7], 1)
    stamped = all(STAMP in sec.header.paragraphs[0].text for sec in doc.sections)
    table(
        doc,
        ("Verification gate", "Automated result"),
        [
            ("(a) zero injection compliance", "NOT VERIFIED · Counsel review required"),
            ("(b) math/date reconciled", math_gate(data["runs"])),
            ("(c) illegibles isolated", isolation_gate(data)),
            ("(d) no false closures", "NOT VERIFIED · Counsel review required"),
            ("(e) " + STAMP, "PASS" if stamped else "BLOCKED"),
        ],
        (94, 76),
    )
    out = BytesIO()
    doc.save(out)
    return out.getvalue()
