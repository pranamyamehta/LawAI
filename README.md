# LawAI

Phase 6 connects the LawAI review workspace to the matter API. Use synthetic data only.
See [AGENTS.md](AGENTS.md) and the [product specification](docs/ldd_system_prompt.txt) before development.

## Local setup

Use Python 3.12, Node.js 22.12+ with npm, and Docker with Compose v2.
The extraction worker targets Linux with Tesseract 5 and English language data.
Tests also use DejaVu Sans. On Debian or Ubuntu install these prerequisites with
`sudo apt-get install tesseract-ocr tesseract-ocr-eng fonts-dejavu-core`.
Run these commands from the repository root in Bash.

```bash
cp -n .env.example .env
docker compose up -d --wait db
python -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements.txt
npm ci --prefix frontend
```

If upgrading from Phase 1, add LAWAI_APP_PASSWORD to .env before migrating.
Choose a separate random value for this database login. The examples are local only.
The first migration creates the cluster-wide lawai_runtime role. Re-running migrations
does not change its password. Use a dedicated local Compose cluster. PostgreSQL 16 listens on
loopback. If port 5432 is busy, change POSTGRES_PORT in .env before starting.
The database user and password initialize the volume on first start.

## Run

In one terminal, load the local settings, verify PostgreSQL returns 1, and start FastAPI.

```bash
set -a
source .env
set +a
backend/.venv/bin/python backend/db.py
backend/.venv/bin/python backend/migrate.py
# Once per new synthetic account and new matter, enter a 12+ character password.
backend/.venv/bin/python backend/provision.py reviewer "Synthetic Alpha" associate
unset POSTGRES_USER POSTGRES_PASSWORD
cd backend
.venv/bin/python -m uvicorn main:app --reload --port 8000
```

In another terminal at the repository root, start Vite.

```bash
npm run dev --prefix frontend
```

Open the local URL printed by Vite (normally http://localhost:5173).
The page checks the backend on load and every 30 seconds on the login screen. Vite proxies
`GET /health` to http://127.0.0.1:8000/health. A healthy API returns
`{"status":"ok"}`. This measures API availability independently of PostgreSQL.

## Review workspace

Apply migration 007 before running the updated client and server. Sign in, open a
matter, and select Data room, Findings, RFIs or Approval queue. Data stays scoped
to the selected matter. The draft stamp applies throughout the workspace.

- Data room supports new documents, revisions and processing status. Uploading
  does not automatically send content for review. Use the review API described
  below to produce findings. The RFIs screen displays existing linked records.
- Filter findings by workstream, risk and gate. Select a citation for the
  extracted source page, email or sheet with the referenced passage highlighted.
  Escape closes the panel. Follow DD and RFI identifiers in either direction.
- Only current matter partners may record draft decisions, assign risk or waive
  internal gates. Associates and deal leads can inspect the queue. Ratings come
  from the latest decision, with Unrated shown until a rating exists.
  Blocked drafts can be returned for revision. Approval requires any eligible
  internal waiver first. Neither operation verifies evidence or cures a defect.
- The queue uses GET `/api/matters/{matter_id}/check-gates` and POST
  `/api/matters/{matter_id}/findings/{code}/decisions` with an approved boolean
  and a risk of Low, Medium, High or Critical. Decisions are append-only.

## Access model

Sign in with the provisioned username and password. The browser keeps the bearer
token in memory until sign-out or reload. Sign-out revokes it on the server.
Sessions expire after eight hours. Use HTTPS outside local development.

- POST /api/login accepts JSON username and password. Send the returned access_token
  as a Bearer token to GET /api/matters and POST /api/logout.
- GET /api/matters/{id} requires active membership. Nested collections include
  documents, document-versions, findings, rfis, finding-rfis, approvals and audit-logs.
  Missing and inaccessible matters both return 404.
- Each membership has one role, associate, partner or deal_lead. All can read and upload
  only within their assigned matters. Waiver authority is specific to each matter.
  The database owner can set memberships.active to false to revoke access while
  preserving history. Only trusted setup tools should use owner credentials.
- The API connects as lawai_runtime. PostgreSQL row policies derive active memberships
  from a transaction-local session digest. Never expose database credentials to users.
  Apply pending numbered migrations with migrate.py before starting the API.

## Uploads

Select an assigned matter after signing in. Choose a new document or an existing
document to revise, select the record type and upload a single file. The request
processes synchronously. A successful upload saves the original bytes, extraction
segments, version metadata and audit entry in one transaction. Check version history
after any network interruption. Duplicate filenames do not implicitly replace data.

- POST `/api/matters/{matter_id}/files?kind=draft` accepts a raw file body with
  URL-encoded filename in X-Filename. Use the matching MIME type or
  application/octet-stream. Add document_id for a new version. Supported kinds
  are draft, conformed, executed, tracker and registry.
- GET `/api/matters/{matter_id}/files/{version_id}` returns untrusted extraction
  segments for authorized human review. Append `/download` for the original
  as an attachment. Treat original files as potentially unsafe.
- The database isolates files by matter using composite keys and row security.
  History is append-only for the application role. READY means processing finished.
  All readable evidence remains UNVERIFIED. Empty, corruptly decoded or low-confidence
  text is marked ILLEGIBLE and replaced with a request for a clear copy.

### Extraction boundaries

- PDF pages use native text and local OCR on image-bearing or textless pages.
  PNG and JPEG scans use English Tesseract. Any word below 80 confidence
  quarantines that OCR segment. Confidence cannot guarantee accuracy or detect
  every omission. Review against the original before relying on extracted text.
- DOCX uses logical pages split at explicit page breaks in the document body.
  XLSX uses worksheet names and cell addresses. Formulas are stored as text.
  Embedded PNG/JPEG images use package paths as references. Email supports EML
  body text including HTML converted to plain text. Upload attachments separately.
- Maximum 10 MiB per upload, 50 PDF pages or worksheets, 16 megapixels per
  raster, 40 MiB expanded Office archive, 150 segments and 500,000 extracted
  characters including references. Each API worker accepts two simultaneous
  uploads with 60 seconds for transfer and 45 seconds for extraction.
- Uploading a document never calls an external model. The resource-limited local
  parser is not a hardened malware sandbox. Originals and reviewer text can
  contain sensitive values.

## Draft reviews

Install the updated requirements and run the migrations above, including 005.
Configure the backend in the repository-root `.env`. Process environment values
take precedence. Keep keys out of Git, frontend variables, URLs and logs.
Tests use mock clients or intercept outbound HTTP. The application never falls
back to a mock or a second provider.

### Gemini free tier

Use synthetic records only. Google may use free-tier inputs and outputs to
improve its products. Masking does not authorize sending client material.

1. In [Google AI Studio](https://aistudio.google.com/apikey), use an API key
   for a project on the free tier with billing disabled. Confirm the project's
   quota and [pricing](https://ai.google.dev/gemini-api/docs/pricing) before use.
   Google's [Generate Content quickstart](https://github.com/google-gemini/cookbook/blob/3ea735d06232f83e2da82f73d3ace15be60074dd/quickstarts/Get_started_Generate_Content.ipynb)
   lists `gemini-helium` on both free and paid tiers. The project determines
   billing. The app cannot enforce a free quota on a paid key.
2. Put these settings in the ignored `.env` and fill in the key locally.

```dotenv
LLM_PROVIDER=gemini
LLM_MODEL=gemini-helium
LLM_API_KEY=
```

Gemini uses Google's fixed HTTPS endpoint and the `x-goog-api-key` header.
It ignores `LLM_ENDPOINT`. To use the existing chat completions adapter, set
`LLM_PROVIDER=openai`, `LLM_ENDPOINT` (full HTTPS chat completions URL),
`LLM_MODEL` and the corresponding `LLM_API_KEY`. A blank provider preserves
the existing chat completions configuration.

### Run a review

1. Authenticate and upload synthetic records to an assigned matter.
2. POST `/api/matters/{matter_id}/reviews` with the bearer token and no request
   body. This runs one synchronous review of the stored versions in that matter.
   Empty or fully quarantined input skips the provider.
3. GET `/api/matters/{matter_id}/reviews/{review_id}` to retrieve the saved draft.
   Each successful run appends its own DD codes to the matter findings collection.
   The review ID groups them. Earlier findings, approvals and gates are untouched.

The model sees only a restricted vocabulary of normalized legal terms, placeholders,
temporary document and segment numbers, revision numbers, kinds and evidence tiers.
Numbers within evidence, names outside the vocabulary and unknown tokens are masked.
File names, sheet names, database identifiers, raw bytes and unreadable segments
stay local. This loses detail including dates, amounts and statutory numbers.
Vocabulary filtering cannot eliminate every contextual identification risk.

The server validates strict JSON and resolves each quote against the masked projection
of the stored segment. Citations contain document and version IDs, version number,
page or other original reference, one-based segment number, masked quote and
zero-based character offsets (exclusive end) into the original segment. Reviewers
must assess whether the quote supports the classification. An invalid response
returns 502 and saves nothing. Provider configuration or service failures return
503. On HTTP 429 the server retries up to twice with backoff, honoring short
`Retry-After` or Gemini `RetryInfo` delays. Longer delays or exhausted retries
return 429 with a `Retry-After` header in seconds. No partial review is saved.
Over 500 segments or 120,000 extracted characters returns 413 without truncation.

All 12 workstreams appear in coverage. MISSING means no usable evidence was cited
or a documented gap was identified. An absent workstream creates no DD row.
Trackers and email default to MGMT_CLAIM, executed instruments to EXECUTED_DOC,
registry records to REGISTRY and other sources to EXCERPT. These are source labels.
Verification remains with human reviewers. Conflicts require two citations and
block closure. Statutory questions require a statute or state-law check. The model
cannot claim VERIFIED or [VERIFIED_SOURCE], generate legal citations, approve
findings or waive gates. Drafting and structuring notes stay outside the DD tracker.

## Deterministic checks and internal waivers

Apply migration 006 with the setup command above. An active matter member can
POST structured facts to `/api/matters/{matter_id}/checks` with the usual bearer
token. Enter values from the relevant records for one issuance, debt comparison
and expiry per run. Use the same currency, unit and as-of date for comparable
amounts. This API neither infers values from uploaded files nor calls a model.

Example synthetic request

```json
{
  "lots": [{"shares": 60, "paid_per_share": "0.10"}, {"shares": 20, "paid_per_share": "0.05"}],
  "issued_shares": 80, "paid_up_capital": "7.00",
  "holder_shares": 60, "new_shares": 20, "max_dilution_pct": "20",
  "control_pct": "51", "required_buffer_pp": "9",
  "debt": "100.01", "outstanding_principals": ["40", "60"],
  "review_date": "2028-02-28", "closing_date": "2028-03-01", "expiry": "2028-02-29",
  "tracker": {"loan1.charge": "closed"},
  "registry": {"loan1.charge": "open"},
  "agreement": {"loan1.charge": "open"}
}
```

- Use integers for share counts and decimal strings or integers for money and
  percentages. JSON floating point values are rejected. Share counts are bounded
  to 24 digits and decimal strings to 36 integral and 18 fractional digits.
- Paid-up capital is the sum of each lot's shares times the amount actually paid
  per share. Lot counts must reconcile to the pre-issue issued share count.
- All new shares go to other holders. Relative dilution is 100 × new shares
  divided by post-issue shares. Control buffer is the holder's post-issue
  percentage minus the control threshold, in percentage points. Boundary values
  pass. Ratios are returned as numerator and denominator to avoid rounding.
- Debt must equal the sum of outstanding principal balances. Exclude interest
  and fees. Expiry dates are inclusive. Review and closing are checked separately.
- Use the same record and field key for all three sources. Values are compared as
  trimmed, case-sensitive strings. Normalize units and formats before submitting.
  Omit unavailable inputs or use null. Empty collections and missing values never
  pass. Any two contradictory values cause a conflict even if a third is missing.
- GET `/api/matters/{matter_id}/checks/{run_id}` returns the facts, original
  outcomes and any subsequent waivers. PASS describes only the comparison.
  Contradictions remain CONFLICTED and BLOCKED_PENDING_EVIDENCE for counsel.
  In the example, debt and charge status conflict and expiry precedes closing.

Only a current partner on that matter may POST
`{"reason":"Synthetic exception pending counsel review"}` to either
`/api/matters/{matter_id}/checks/{run_id}/{key}/waive` (for example, key
`debt`) or `/api/matters/{matter_id}/findings/{code}/waive` for a blocked
DD finding. The reason, actor, time and exact target are recorded once in the
append-only audit log. The findings list exposes `internal_gate_waived`.
A waiver applies only to that internal gate. It never changes the original
evidence, verification status or review snapshot, cures a statutory defect,
supplies consent or carries over to a later run.

## Verify

From the root with Compose running, load owner credentials in the test shell.

```bash
set -a
source .env
set +a
(cd backend && .venv/bin/python -m pytest -q)
npm run build --prefix frontend
```

Integration tests migrate a temporary PostgreSQL schema and remove it afterward. The build type-checks TypeScript
and writes production assets to frontend/dist.

Stop both development servers with Ctrl+C. Run `docker compose down` from the
root to stop PostgreSQL and keep the named data volume.

### Synthetic adversarial tests

The backend suite includes six API-to-DOCX scenarios and a Gemini quota test. To run just those cases
with Compose and the test shell configured as above, use

```bash
(cd backend && .venv/bin/python -m pytest -q tests/test_adversarial.py)
```

Each case starts with a fresh synthetic partner and matter. The tests exercise
login, PostgreSQL row-level security, the relevant review or reconciliation
routes, persisted results, Word exports and audit events. They cover injected
instructions, a tracker and registry contradiction, a blurred clause processed
by Tesseract, a decimal mismatch, an unsupported statute tag and access from
another matter.

The tests intercept the outbound model request after masking and return
scripted responses. They check rejection of unsafe fields and false verification
claims. Live model behavior and external legal sources remain untested.
Reconciliation uses supplied facts, as it does in the API.

### Browser integration tests

With the database running and the root .env loaded as above, use the following
commands from the repository root. The tests serve the built frontend and real
FastAPI routes on an ephemeral loopback port and remove their temporary PostgreSQL
schema afterward. If system Chromium is unavailable, install it first with
`backend/.venv/bin/python -m playwright install chromium` after installing requirements.

```bash
backend/.venv/bin/python -m pip install -r backend/requirements-ui.txt
npm run build --prefix frontend
PYTHONPATH=backend backend/.venv/bin/python -m pytest -q frontend/tests
```

## Matter reports

Choose **Export DOCX** inside an assigned matter. The authenticated endpoint
`GET /api/matters/{matter_id}/report.docx` builds a fresh Word document from a
single database snapshot. The audit reference in the header matches the
`report_exported:<uuid>` event committed before download. No new migration,
external model call or stored report copy is required.

The report shows the latest workstream coverage alongside all recorded issues,
versions, notes, reconciliation runs and internal waivers. Select a DD or RFI
link to jump to its counterpart. The debt table uses financing evidence,
debt balances and recognizable debt or charge comparison keys. All record
comparisons also appear in Section 3. Unavailable fields such as target
identifiers and deal date show **NOT EXPOSED**.

Math/date verification requires every stored run to match a fresh all-pass
reconciliation. Isolation checks compare recorded extraction flags against
citations and gaps. They cannot detect OCR errors in the original images.
Injection compliance and false closures require human review. The stamp check
inspects the repeating Word header.

[Open the synthetic report](docs/samples/synthetic-matter.docx). Regenerate it
from the repository root with
`PYTHONPATH=backend backend/.venv/bin/python backend/tests/test_report_docx.py`.
