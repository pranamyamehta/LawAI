# LawAI

Phase 2 covers login, per-matter roles and read-only matter data. Use synthetic data only.
See [AGENTS.md](AGENTS.md) and the [product specification](docs/ldd_system_prompt.txt) before development.

## Local setup

Use Python 3.12, Node.js 22.12+ with npm, and Docker with Compose v2.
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
The page checks the backend on load and every 15 seconds. Vite proxies
`GET /health` to http://127.0.0.1:8000/health. A healthy API returns
`{"status":"ok"}`. This measures API availability independently of PostgreSQL.

## Access model

Sign in with the provisioned username and password. The browser keeps the bearer
token in memory until sign-out or reload. Sign-out revokes it on the server.
Sessions expire after eight hours. Use HTTPS outside local development.

- POST /api/login accepts JSON username and password. Send the returned access_token
  as a Bearer token to GET /api/matters and POST /api/logout.
- GET /api/matters/{id} requires active membership. Nested collections include
  documents, document-versions, findings, rfis, finding-rfis, approvals and audit-logs.
  Missing and inaccessible matters both return 404.
- Each membership has one role, associate, partner or deal_lead. All have read access
  only within their assigned matters. There is no global override or waiver endpoint.
  The database owner can set memberships.active to false to revoke access while
  preserving history. Only trusted setup tools should use owner credentials.
- The API connects as lawai_runtime. PostgreSQL row policies derive active memberships
  from a transaction-local session digest. Never expose database credentials to users.
  Apply pending numbered migrations with migrate.py before starting the API.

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
