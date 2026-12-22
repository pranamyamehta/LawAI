# LawAI

Development scaffold only. Use synthetic data only. No product features, schemas, or seed data are included.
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

The example password is for local development only. PostgreSQL 16 listens on
loopback. If port 5432 is busy, change POSTGRES_PORT in .env before starting.
The database user and password initialize the volume on first start.

## Run

In one terminal, load the local settings, verify PostgreSQL returns 1, and start FastAPI.

```bash
set -a
source .env
set +a
backend/.venv/bin/python backend/db.py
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

## Verify

```bash
(cd backend && .venv/bin/python -m pytest -q)
npm run build --prefix frontend
```

The test runs in process without a database. The build type-checks TypeScript
and writes production assets to frontend/dist.

Stop both development servers with Ctrl+C. Run `docker compose down` from the
root to stop PostgreSQL and keep the named data volume.
