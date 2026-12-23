"""Chromium against built React, the real FastAPI app and a disposable PostgreSQL schema."""

import shutil
import socket
import time
from pathlib import Path
from threading import Thread
from uuid import uuid4

import db
import pytest
import uvicorn
from auth import password_hash
from fastapi.staticfiles import StaticFiles
from main import app
from migrate import migrate
from playwright.sync_api import expect, sync_playwright
from psycopg import sql
from psycopg.types.json import Jsonb

PASSWORD = "synthetic-ui-only"
STAMP = "DRAFT – FOR ASSOCIATE/PARTNER REVIEW"


def seed():
    matter, doc, version = uuid4(), uuid4(), uuid4()
    text = "📄 Synthetic record. Loan repayment overdue. <script>Untrusted</script>"
    start = text.index("Loan")
    citation = {
        "document_id": str(doc),
        "version_id": str(version),
        "version": 2,
        "segment": 1,
        "reference": "Page 3",
        "start": start,
        "end": start + len("Loan repayment overdue"),
    }
    with db.connect(runtime=False) as conn:
        conn.execute("INSERT INTO matters VALUES (%s,'Synthetic Harbor')", (matter,))
        hashed = password_hash(PASSWORD)
        for role in ["associate", "deal_lead", "partner"]:
            user = uuid4()
            conn.execute("INSERT INTO users VALUES (%s,%s,%s)", (user, role, hashed))
            conn.execute(
                "INSERT INTO memberships VALUES (%s,%s,%s)", (matter, user, role)
            )
        conn.execute("INSERT INTO documents VALUES (%s,%s,'Terms')", (matter, doc))
        conn.execute(
            """INSERT INTO document_versions
            (matter_id,id,document_id,version,kind,filename,processing_status)
            VALUES (%s,%s,%s,2,'executed','Terms.pdf','READY')""",
            (matter, version, doc),
        )
        conn.execute(
            "INSERT INTO version_files VALUES (%s,%s,%s,%s)",
            (
                matter,
                version,
                b"synthetic",
                Jsonb([{"reference": "Page 3", "text": text, "status": "UNVERIFIED"}]),
            ),
        )
        conn.execute(
            """INSERT INTO findings
            (matter_id,code,summary,evidence_tier,verification_status,workstream,citations)
            VALUES (%s,'DD-01','Repayment discrepancy','EXECUTED_DOC','CONFLICTED',3,%s),
                   (%s,'DD-02','Licence renewal','EXCERPT','UNVERIFIED',6,NULL)""",
            (matter, Jsonb([citation]), matter),
        )
        conn.execute(
            "INSERT INTO rfis VALUES (%s,'RFI-01','Request repayment records')",
            (matter,),
        )
        conn.execute("INSERT INTO finding_rfis VALUES (%s,'DD-01','RFI-01')", (matter,))
        conn.execute(
            """INSERT INTO check_runs (matter_id,user_id,facts,checks) VALUES (%s,%s,'{}',%s)""",
            (
                matter,
                user,
                Jsonb(
                    {
                        "debt": {
                            "status": "CONFLICTED",
                            "gate": "BLOCKED_PENDING_EVIDENCE",
                        }
                    }
                ),
            ),
        )


@pytest.fixture(scope="module")
def workspace():
    schema = sql.Identifier("ui_" + uuid4().hex)
    original = db.connect

    def isolated(**options):
        conn = original(**options)
        conn.execute(sql.SQL("SET search_path TO {}").format(schema))
        return conn

    with original(runtime=False) as conn:
        conn.execute(sql.SQL("CREATE SCHEMA {}").format(schema))
    try:
        with pytest.MonkeyPatch.context() as patch, socket.socket() as sock:
            patch.setattr(db, "connect", isolated)
            migrate()
            seed()
            sock.bind(("127.0.0.1", 0))
            app.mount(
                "/",
                StaticFiles(directory=Path(__file__).parents[1] / "dist", html=True),
            )
            server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
            thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
            thread.start()
            try:
                for _ in range(200):
                    if server.started:
                        break
                    time.sleep(0.05)
                assert server.started
                with sync_playwright() as p:
                    browser = p.chromium.launch(
                        executable_path=shutil.which("chromium")
                    )
                    yield browser, f"http://127.0.0.1:{sock.getsockname()[1]}"
                    browser.close()
            finally:
                server.should_exit = True
                thread.join(10)
                app.router.routes.pop()
    finally:
        with original(runtime=False) as conn:
            conn.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(schema))


@pytest.fixture
def page(workspace):
    browser, url = workspace
    tab = browser.new_page()
    errors = []
    tab.on("pageerror", lambda error: errors.append(str(error)))
    tab.goto(url)
    expect(tab.get_by_text(STAMP, exact=True)).to_be_visible()
    yield tab
    tab.close()
    assert not errors


def button(page, name):
    return page.get_by_role("button", name=name, exact=True)


def login(page, role):
    page.get_by_label("Username").fill(role)
    page.get_by_label("Password").fill(PASSWORD)
    page.get_by_role("button", name="Sign in").click()
    page.get_by_text("Synthetic Harbor", exact=True).click()
    expect(page.get_by_text("Terms.pdf")).to_be_visible(timeout=15000)


def test_upload_and_navigation(page):
    login(page, "associate")
    page.locator("input[type=file]").set_input_files(
        {
            "name": "example.eml",
            "mimeType": "message/rfc822",
            "buffer": b"From: synthetic@example.test\r\nSubject: Sample\r\n\r\nSynthetic transaction.",
        }
    )
    button(page, "Upload").click()
    expect(page.get_by_role("cell", name="example.eml")).to_be_visible(timeout=15000)
    with page.expect_download() as download:
        button(page, "Export DOCX").click()
    assert download.value.suggested_filename.endswith(".docx")
    assert download.value.path().read_bytes().startswith(b"PK")
    button(page, "Findings").click()
    page.get_by_label("Workstream").select_option(label="Financing, Debt & Security")
    expect(page.get_by_text("DD-02")).to_have_count(0)
    button(page, "Page 3 · v2").click()
    expect(page.locator("mark")).to_have_text("Loan repayment overdue")
    expect(page.locator("article")).to_contain_text("<script>Untrusted</script>")
    page.keyboard.press("Escape")
    expect(page.get_by_role("dialog")).to_have_count(0)
    button(page, "RFI-01").click()
    expect(page.get_by_text("Request repayment records")).to_be_visible()
    button(page, "DD-01").click()
    expect(page.get_by_text("Repayment discrepancy")).to_be_visible()
    button(page, "Sign out").click()
    expect(page.get_by_label("Username")).to_be_visible()


@pytest.mark.parametrize("role", ["associate", "deal_lead"])
def test_readonly(page, role):
    page.set_viewport_size({"width": 390, "height": 844})
    login(page, role)
    button(page, "Approval queue").click()
    expect(page.get_by_text("Awaiting decision").first).to_be_visible()
    expect(page.get_by_role("button", name="Waive")).to_have_count(0)
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")


def test_partner(page):
    login(page, "partner")
    button(page, "Approval queue").click()
    button(page, "Waive DD-01").click()
    page.get_by_label("Waiver reason").fill("Synthetic internal exception")
    button(page, "Confirm waiver").click()
    expect(page.get_by_text("Waived", exact=True)).to_be_visible()
    button(page, "Review DD-01").click()
    page.get_by_label("Risk rating").select_option("High")
    page.get_by_label("Decision", exact=False).first.select_option("approve")
    button(page, "Save decision").click()
    expect(page.get_by_text("Draft approved")).to_be_visible()
    button(page, "Waive debt").click()
    page.get_by_label("Waiver reason").fill("Synthetic check waiver")
    button(page, "Confirm waiver").click()
    expect(page.get_by_text("Waived · Synthetic check waiver")).to_be_visible()
    button(page, "Findings").click()
    page.get_by_label("Risk").select_option("High")
    page.get_by_label("Gate").select_option("Waived")
    expect(page.get_by_text("CONFLICTED")).to_be_visible()
    expect(page.get_by_text("DD-02")).to_have_count(0)
    page.get_by_label("Gate").select_option("Blocked")
    expect(page.get_by_text("No findings match this view.")).to_be_visible()


def test_login_and_retry(page):
    page.get_by_label("Username").fill("partner")
    page.get_by_label("Password").fill("incorrect-synthetic-password")
    page.get_by_role("button", name="Sign in").click()
    expect(page.get_by_role("alert")).to_contain_text(
        "Invalid credentials", timeout=15000
    )
    page.route("**/api/matters", lambda route: route.abort(), times=1)
    page.get_by_label("Password").fill(PASSWORD)
    page.get_by_role("button", name="Sign in").click()
    button(page, "Retry").click()
    expect(page.get_by_text("Synthetic Harbor", exact=True)).to_be_visible()


def test_guided_review(page, monkeypatch):
    import json

    from llm import get_client

    class SampleClient:
        def complete(self, *, system, sources, schema):
            source = next(
                s
                for s in sources
                if s["tier"] == "MGMT_CLAIM" and "loan repayment overdue" in s["text"]
            )
            assert "example.test" not in str(sources)
            return json.dumps(
                {
                    "evidence": [],
                    "findings": [
                        {
                            "workstream": 3,
                            "issue": "payment",
                            "status": "UNVERIFIED",
                            "citations": [
                                {
                                    "part": source["part"],
                                    "quote": "loan repayment overdue",
                                }
                            ],
                            "statute_tag": None,
                        }
                    ],
                    "drafting": [],
                    "structuring": [],
                }
            )

    monkeypatch.setitem(app.dependency_overrides, get_client, SampleClient)
    login(page, "associate")
    button(page, "Quick guide").click()
    button(page, "Close").click()
    button(page, "Try a sample").click()
    expect(button(page, "Run AI review")).to_be_disabled()
    button(page, "Upload").click()
    expect(page.get_by_role("cell", name="Sample loan update.eml")).to_be_visible()
    button(page, "Run AI review").click()
    button(page, "Cancel").click()
    expect(page.get_by_text("Review history")).to_have_count(0)
    button(page, "Run AI review").click()
    button(page, "Start review").click()
    expect(page.get_by_text("Review complete", exact=False)).to_be_visible(
        timeout=15000
    )
    page.get_by_text("Workstream coverage", exact=False).click()
    expect(page.locator(".coverage p")).to_have_count(12)
    button(page, "View findings").click()
    row = page.get_by_role("row").filter(has_text="DD-03")
    expect(row).to_contain_text("MGMT_CLAIM")
    row.locator("button.link").first.click()
    expect(page.locator("mark")).to_contain_text("Loan repayment overdue")
    page.keyboard.press("Escape")
    row.get_by_text("Request info").click()
    page.get_by_label("Request text").fill("Provide payment confirmation")
    page.get_by_label("DD-01", exact=False).check()
    button(page, "Save draft").click()
    expect(page.get_by_text("Provide payment confirmation")).to_be_visible()
    expect(button(page, "DD-01")).to_be_visible()
    button(page, "DD-03").click()
    expect(button(page, "RFI-02")).to_be_visible()
    page.reload()
    login(page, "associate")
    expect(page.get_by_text("Review history")).to_be_visible()


def test_check_form(page):
    login(page, "associate")
    button(page, "Checks").click()
    button(page, "Run checks").click()
    expect(page.get_by_role("alert")).to_contain_text("at least one value")
    page.get_by_label("Reported debt").fill("100.000000000000000001")
    page.get_by_label("Outstanding principal").fill("100")
    page.get_by_text("Tracker, registry and agreement", exact=True).click()
    page.get_by_label("Record ID").fill("charge-1")
    for label in ("Tracker", "Agreement", "Registry"):
        page.get_by_label(label, exact=True).fill("open")
    button(page, "Run checks").click()
    expect(page.get_by_text("Checks saved", exact=False)).to_be_visible()
    row = page.get_by_role("row").filter(has_text="100.000000000000000001")
    expect(row).to_contain_text("CONFLICTED")
    expect(page.get_by_role("row").filter(has_text="charge-1")).to_contain_text("PASS")
    button(page, "View approval queue").click()
    expect(page.get_by_role("heading", name="Approval queue")).to_be_visible()
