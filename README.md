# LawAI

LawAI is a draft legal due diligence workspace. Use synthetic data only.
Read [AGENTS.md](AGENTS.md) and the [product specification](docs/ldd_system_prompt.txt)
before development.

## Windows · start from VS Code PowerShell

Use **File → Open Folder** to open the LawAI folder containing `start.cmd`.
Everything runs locally on 64-bit Windows, including PostgreSQL. No Docker,
WSL, Bash, administrator terminal or PowerShell execution-policy change is needed
to run the app. The extensionless `start` file is for Bash. If Windows asks
which app to use, cancel that dialog and include **.cmd**.

### First run

Check the prerequisites in **Terminal → New Terminal** with PowerShell selected.

```powershell
python --version
node --version
npm.cmd --version
```

Use 64-bit Python 3.12 and Node.js 22.12 or newer with npm. The `py`
launcher is optional. If `python` or `py` is missing, try `.\start.cmd`
first. It checks common Python 3.12 installation folders, the launcher
and `python.exe` on PATH. If a prerequisite is missing, install the relevant
package below, then fully quit and reopen VS Code to refresh PATH.

```powershell
winget install -e --id Python.Python.3.12
winget install -e --id OpenJS.NodeJS.LTS
```

For scanned PDFs and images, install Tesseract 5 with English data.
The launcher checks PATH and the usual
`C:\Program Files\Tesseract-OCR\tesseract.exe` location.

```powershell
winget install -e --id UB-Mannheim.TesseractOCR
```

### Start every time

```powershell
.\start.cmd
```

You can also press **Ctrl+Shift+B** in VS Code. On the first run allow time
for downloads. The launcher creates the Windows virtual environment, installs
the dependencies and PostgreSQL 16 binaries, creates an ignored `.env` with
random database passwords if absent, applies migrations and starts both servers.
It preserves an existing `.env`. If the new database has no users, choose a
**12–256 character** password at the hidden prompt. Sign in as **reviewer**
to open **Synthetic Alpha** as an associate. Use the same login next time.

- Open [LawAI](http://127.0.0.1:5173/) if the browser stays closed.
  [API health](http://127.0.0.1:8000/health) and
  [API docs](http://127.0.0.1:8000/docs) run on port 8000.
- Press **Ctrl+C** to stop the web servers. If prompted to terminate the
  batch job, enter **Y**. Run `.\start.cmd stop` to stop PostgreSQL.
- Run `.\start.cmd install` to refresh dependencies after a lockfile or
  requirements change. Use `.\start.cmd --no-open` to skip browser launch.
- For breakpoints install Microsoft's Python and Python Debugger extensions
  and Chrome. After first setup, stop the web servers and use **Run and Debug
  → LawAI: Debug all → F5**. This launches the Windows Python interpreter and Vite.
- The local database lives in `.lawai\pgdata` under this checkout. Keep it
  and the matching `.env` private and outside cloud-synced folders. This database
  is separate from any Docker volume or installed PostgreSQL service. Data is
  not imported automatically. New configurations use loopback port 55432.
  If your existing `.env` uses an occupied port, run `.\start.cmd stop`,
  change `POSTGRES_PORT` to an unused port and start again.

For optional [Gemini reviews](#gemini-free-tier), edit the generated `.env`
in VS Code and restart. Keep `LLM_ENDPOINT` empty and enter your free-tier
project key only in the local file. Login and uploads work without a key.

```dotenv
LLM_PROVIDER=gemini
LLM_MODEL=gemini-helium
LLM_API_KEY=
```

**Windows setup ends here.** Continue to the [review workspace](#review-workspace).

## Linux · everyday startup

After the [one-time setup](#linux-setup-in-vs-code), start Docker and press
**Ctrl+Shift+B** in VS Code, or run this from the repository root in Bash.

```bash
./start
```

The launcher starts PostgreSQL, applies pending migrations, checks the
database connection, waits for FastAPI and launches Vite with your browser.
If the browser stays closed, open [LawAI](http://127.0.0.1:5173/).
Use your existing login. Run `./start --no-open` to skip the browser.

Press **Ctrl+C** once in the launcher terminal to stop both web servers.
PostgreSQL stays running. To stop it too, run `docker compose stop db`.
Your database, login and `.env` are preserved.

## Linux setup in VS Code

### 1. Open the repository and check prerequisites

Use **File → Open Folder** to open the LawAI root containing `docker-compose.yml`,
`backend/`, `frontend/` and `.vscode/`. Run commands in a Bash terminal at that root.
These Linux instructions use Bash 4.3+ and curl.

Install these tools first.

- Python 3.12 with `venv` and pip. On Ubuntu 24.04 the packages are
  `python3.12` and `python3.12-venv`.
- Node.js 22.12+ and npm. The clean setup was exercised with Node 24.
- A running Docker engine with Compose v2 supporting `up --wait`.
  Compose supplies PostgreSQL 16. No host database installation is needed.
- Tesseract 5 with English data and DejaVu Sans for OCR and tests.
  On Debian or Ubuntu run
  `sudo apt-get install curl tesseract-ocr tesseract-ocr-eng fonts-dejavu-core`.
- For debugging install Microsoft's **Python** (`ms-python.python`) and
  **Python Debugger** (`ms-python.debugpy`) extensions. Enable the built-in
  JavaScript Debugger and install Google Chrome for browser breakpoints.

```bash
python3.12 --version
node --version
npm --version
docker info
docker compose version
tesseract --list-langs   # look for eng
```

### 2. Configure the root .env

```bash
cp -n .env.example .env
```

Open `.env` in VS Code. The copy command preserves an existing file.
Keep `POSTGRES_DB=lawai` and `POSTGRES_USER=lawai`. Before first startup,
set distinct local values for `POSTGRES_PASSWORD` (owner) and
`LAWAI_APP_PASSWORD` (restricted API role). The example passwords are
synthetic local defaults. Keep `POSTGRES_PORT=5432` or use a free port
such as `55437` if 5432 is occupied. Use a dedicated Compose project.
The volume initializes the owner once and migrations create `lawai_runtime`
once. Changing these passwords in the file later does not rotate database
credentials. Avoid conflicting exported variables in your shell.

Login, uploads and local tests work with the LLM settings empty. For
[Gemini reviews](#gemini-free-tier), create a key in
[Google AI Studio](https://aistudio.google.com/apikey) using an unpaid
project. Edit these lines in `.env` and paste the key after `LLM_API_KEY=`.

```dotenv
LLM_PROVIDER=gemini
LLM_MODEL=gemini-helium
LLM_API_KEY=
LLM_ENDPOINT=
```

Never put the key in `.env.example`, VS Code configuration, frontend variables
or terminal commands. Restart the backend after editing the file.

### 3. Install, migrate and create a demo login

Use **Terminal → Run Task** and run these tasks in order. Wait for each to finish.

1. **LawAI: Install dependencies** creates `backend/.venv`, installs the
   Python requirements and runs npm's clean install from the frontend lockfile.
2. **LawAI: Create demo login (once)** starts the database, waits for its
   health check, applies all pending numbered SQL migrations, then runs
   `backend/provision.py`. Enter a local password of 12–256 characters at
   the hidden prompt. Success prints the new matter UUID.

There is no pre-seeded login. Sign in as **reviewer** with the password you
just entered. The new account is an **associate** assigned to **Synthetic Alpha**.
Its data room starts empty. Keep this password separate from database credentials.
Skip provisioning on subsequent runs. An existing username causes a duplicate
error. To create a separate partner and new matter use the terminal command
below with a different username, matter name and `partner` in place of `associate`.

### 4. Start or debug

Choose one startup method at a time. Both start PostgreSQL, wait for readiness
and apply pending migrations. Wait for Uvicorn's startup message and Vite's
Local URL before signing in.

- **Run** — choose **Terminal → Run Task → LawAI: Run all**. Open
  [the workspace](http://127.0.0.1:5173/). Both servers share one terminal.
- **Debug** — open **Run and Debug**, select **LawAI: Debug all** and press
  **F5**. This launches Uvicorn in the backend virtualenv and Vite under
  Node. Vite's Local message starts Chrome debugging. Try a breakpoint
  inside `login` in `backend/auth.py` and inside `request` in
  `frontend/src/api.tsx`, then sign in. Python auto-reload is off so the
  debugger stays attached. Restart after Python edits.
- For one component, run **LawAI: Migrate** first, then select **LawAI: FastAPI**
  or **LawAI: Vite and Chrome** in Run and Debug. Run the other component as
  a terminal task if needed.

| Service | Local address |
| --- | --- |
| Login and workspace | [http://127.0.0.1:5173/](http://127.0.0.1:5173/) |
| API health | [http://127.0.0.1:8000/health](http://127.0.0.1:8000/health) |
| Vite health proxy | [http://127.0.0.1:5173/health](http://127.0.0.1:5173/health) |
| FastAPI interactive docs | [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs) |
| PostgreSQL | `127.0.0.1:5432` or your configured `POSTGRES_PORT` |

Vite forwards `/api` and `/health` to port 8000. Both health URLs should return
`{"status":"ok"}`. This tests API availability. Successful login also exercises
PostgreSQL. If the page opens before FastAPI starts, refresh it or allow 30
seconds for the health check. Free ports 8000 and 5173 before starting.

Stop debugging with **Shift+F5** or press **Ctrl+C** in the Run all terminal. Run **LawAI: Stop PostgreSQL** to stop the
database while preserving the named volume.

### Equivalent terminal commands

After step 2, run this once from the repository root. The dotenv CLI loads
the local settings for each Python command without exporting secrets to Vite.

```bash
python3.12 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements.txt
npm ci --prefix frontend
docker compose up -d --wait db
backend/.venv/bin/python -m dotenv -f .env run -- backend/.venv/bin/python backend/migrate.py
backend/.venv/bin/python -m dotenv -f .env run -- backend/.venv/bin/python backend/db.py
# The connectivity check prints 1. Provision only once per new user.
backend/.venv/bin/python -m dotenv -f .env run -- backend/.venv/bin/python backend/provision.py reviewer "Synthetic Alpha" associate
```

On later starts repeat the Compose and migration commands. In terminal 1 run

```bash
backend/.venv/bin/python -m dotenv -f .env run -- env -u POSTGRES_USER -u POSTGRES_PASSWORD backend/.venv/bin/python -m uvicorn main:app --app-dir backend --host 127.0.0.1 --port 8000
```

In terminal 2 at the repository root run

```bash
npm run dev --prefix frontend -- --host 127.0.0.1 --port 5173 --strictPort
```

Use Ctrl+C in both terminals, then `docker compose stop db`.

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
Configure the backend in the repository-root `.env`. The provider reads process
variables first. The dotenv CLI in the run commands populates them from `.env`. Keep keys out of Git, frontend variables, URLs and logs.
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
2. Use the [root environment settings](#2-configure-the-root-env) above and fill in the key locally.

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

## Verify on Linux

From the root with Compose running, let the dotenv CLI load the test database credentials.

```bash
backend/.venv/bin/python -m dotenv -f .env run -- bash -c 'cd backend && .venv/bin/python -m pytest -q'
npm run build --prefix frontend
```

Integration tests migrate a temporary PostgreSQL schema and remove it afterward. The build type-checks TypeScript
and writes production assets to frontend/dist.

### Synthetic adversarial tests

The backend suite includes six API-to-DOCX scenarios and a Gemini quota test. To run just those cases
with Compose and the test shell configured as above, use

```bash
backend/.venv/bin/python -m dotenv -f .env run -- bash -c 'cd backend && .venv/bin/python -m pytest -q tests/test_adversarial.py'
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

With the database running and the root `.env` in place, use the following
commands from the repository root. The tests serve the built frontend and real
FastAPI routes on an ephemeral loopback port and remove their temporary PostgreSQL
schema afterward. If system Chromium is unavailable, install it first with
`backend/.venv/bin/python -m playwright install chromium` after installing requirements.

```bash
backend/.venv/bin/python -m pip install -r backend/requirements-ui.txt
npm run build --prefix frontend
PYTHONPATH=backend backend/.venv/bin/python -m dotenv -f .env run -- backend/.venv/bin/python -m pytest -q frontend/tests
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
