# Medicine Availability and Stock Analysis Portal

Independent project-based internship proposal to the Government of Uttar Pradesh.

**Owner and applicant:** Dipanshu Kumar Pandey · [dipanshudev.com](https://dipanshudev.com) · dkpandeya12@gmail.com

> Independent concept prototype. Synthetic demo data. Not an official government service.

No government emblem, seal, endorsement, real licence verification or government data connection is used.

## Open the demo

Primary Render URL: https://medicine-availability-portal-demo.onrender.com

Separate Sites demo: https://medicine-availability-dipanshu-demo.spectrapackm-6976.chatgpt.site

| Workspace | Username | Password |
| --- | --- | --- |
| Citizen | No login needed | — |
| Pharmacy | `pharmacy.demo` | `Pharmacy@123` |
| Officer | `officer.demo` | `Officer@123` |

Both sign-in forms are prefilled. Role and pharmacy ownership are checked by the server. Switching a navigation item alone does not grant access. Sign-out revokes that session.

## GitHub and Render

Repository: https://github.com/dipk2003/medicine-availability-stock-analysis-portal

The root `render.yaml` provisions the Docker/FastAPI service and PostgreSQL on explicitly selected free plans. See [Render deployment instructions and limits](RENDER.md). The web service honors Render's `PORT`, uses `/api/health` and runs migrations before startup. No hosting credentials or runtime database files are committed.

## Deliverables

- [Visual dashboard guide](artifacts/dashboard-guide.pdf): eight pages, four labelled application screenshots, Hindi/English explanations, architecture, ledger example, impact formulas and walkthrough.
- [One-page applicant summary](artifacts/demo-summary.pdf).
- [Two-minute walkthrough](WALKTHROUGH.md).
- [Four screenshot-ready views](artifacts/screenshots/): citizen, pharmacy, officer overview and reconciliation; additional trend, impact and mobile captures.
- Working React/TypeScript UI, FastAPI/Python API, SQLAlchemy models, Alembic migrations, reproducible seed, Pandas processing, PostgreSQL Docker Compose, sample CSV and automated checks.

## Run locally with Docker

Requires Docker Engine / Docker Desktop with Compose. No paid services, API keys or government credentials are required. Initial image/package downloads need internet; normal operation makes no external model or data-service calls.

```powershell
Copy-Item .env.example .env
docker compose up --build
```

On macOS/Linux, use `cp .env.example .env` followed by the same Compose command.

Open http://localhost:8000 and http://localhost:8000/docs. PostgreSQL is private to the Compose network and persists in the `portal-data` volume. The container runs `alembic upgrade head` before starting FastAPI. Default database credentials are demonstration credentials; `.env` may override `POSTGRES_PASSWORD`. Stop with `docker compose down`; this retains the database volume.

## Run locally without Docker

Requires Node 22+ and Python 3.11+. This convenient mode uses a local SQLite database, `demo.db`; the reference PostgreSQL configuration remains available through Compose.

Windows PowerShell:

```powershell
./start-local.ps1
```

If script execution is disabled on your machine, use the individual commands below instead of changing system policy.

macOS/Linux:

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
npm ci
npm run build
mkdir -p artifacts
cp node_modules/swagger-ui-dist/swagger-ui-bundle.js artifacts/
cp node_modules/swagger-ui-dist/swagger-ui.css artifacts/
alembic upgrade head
uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Equivalent Windows commands: `python -m venv .venv`, `./.venv/Scripts/Activate.ps1`, `python -m pip install -r requirements.txt`, then `npm ci`, `npm run build`, `Copy-Item` the two Swagger assets, `python -m alembic upgrade head`, and `python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000`.

Do not export the Compose `DATABASE_URL` when using SQLite. To point FastAPI at an existing PostgreSQL instance, set `DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST:5432/DATABASE`, run migrations, then launch. Frontend development: run FastAPI on port 8000 and `npm run dev` on port 5173; Vite proxies the API and downloads.

## What works

**Citizen:** English/Hindi controlled-catalogue matching, exact strength/form filters, locality filter, pagination, list/schematic map, details, freshness, synthetic licence review status and a call-to-confirm instruction. The map is a local diagram using fictional coordinates, not navigation or geolocation. No substitutions, dosages or treatment are recommended.

**Pharmacy:** the account is restricted to pharmacy #1. Inventory includes expiry, out-of-stock and stale states. Receipts, sales, customer returns, supplier returns and signed adjustments append immutable source transactions. Updates create a snapshot and audit event. CSV preview validates schema, ownership, quantities, note lengths, cumulative balances and a 200-row limit; confirmation revalidates and commits all rows atomically. Preview makes no changes. Negative balances are rejected. Expired stock remains visible internally and is excluded from public available categories.

**Officer:** synthetic onboarding review, stale register filters, source-linked movement alerts, pharmacy drill-down, time-stamped inspections, physical/declared/ledger comparison, subsequent signed adjustments, audit pagination and CSV/PDF inspection report downloads. Counts never overwrite stock. Historical values remain unchanged after a later adjustment. An issue says “Requires review”, never a proven violation. The seed +90-unit adjustment is source TX-830 in batch #23 and exceeds the illustrative 50-unit review threshold.

**Impact:** editable monthly assumptions annualised ×12 and explicit annual project costs. Officer/pharmacy time is capacity value; citizen travel benefit is separate from public cash. Net public cash = paperwork costs avoided − development − stipend − hosting − security − support. Combined economic value additionally includes time value and citizen benefit. All figures are illustrative, not measured government results. Inputs are not automatically saved between visits; print exports the current scenario.

**API explorer:** live public sample, copyable curl and locally bundled Swagger UI. Public response fields are allowlisted; there are no exact quantities, batch data, inspection schedules or findings. The OpenAPI document describes protected endpoints but does not grant access to their records.

## Reference clock and seed

24 fictional Lucknow stores, 32 catalogue entries and four weeks of synthetic transaction history, plus an opening balance 35 days before the reference. No real phone numbers, patient records or prescriptions are included.

`DEMO_REFERENCE_TIME=2026-12-10T06:30:00+00:00` is 10 December 2026, 12:00 IST. Seeded freshness and expiry use this **fixed demonstration clock**, so presentation examples do not drift. New actions use actual UTC timestamps; the UI displays IST. `FRESHNESS_HOURS` defaults to 48 for the Python reference. The hosted adapter uses the same fixed 48-hour threshold.

Seed examples:

| Case | Store / batch | Declared | Ledger | Physical | Difference |
| --- | --- | --- | --- | --- | --- |
| Ordinary | #1 Aarogya / #1 | 155 | 155 | 155 | 0 |
| Discrepancy | #2 Savera / #23 | 248 | 248 | 235 | −13 |

Ledger formula: opening + receipts + customer returns − sales − supplier returns + signed adjustments. A later change does not rewrite an existing inspection's recorded balances.

Use the officer's **Reset synthetic demo** button and explicit confirmation to restore all stock, inspections, issues and audit examples. Reset intentionally removes current demo changes, logs the reset and retains existing demo sessions. Python can disable this endpoint with `DEMO_MODE=false`.

## REST API

Interactive documentation: `/docs`. Machine-readable schema: `/openapi.json`.

| Method and path | Access | Purpose |
| --- | --- | --- |
| `POST /api/auth/login`, `/api/auth/logout` | Demo credentials / bearer session | Login and revoke session |
| `GET /api/meta`, `/api/health`, `/api/catalogue` | Public | Demo metadata and controlled catalogue |
| `GET /api/public/availability` | Public | `q`, `medicine_id`, `strength`, `form`, `locality`, `page`, `page_size` |
| `GET /api/public/pharmacies/{id}` | Public | Permitted pharmacy details only |
| `GET /api/pharmacy/inventory`, `/api/pharmacy/ledger/{batch_id}` | Pharmacy owner | Internal inventory and source movements |
| `POST /api/pharmacy/movements` | Pharmacy owner | Append stock transaction |
| `POST /api/pharmacy/import/preview`, `/commit` | Pharmacy owner | Validate/preview and atomically import CSV |
| `GET /api/officer/overview`, `/reconciliation/{pharmacy_id}` | Officer | Register, review issues, history and comparison |
| `GET /api/officer/batches/{batch_id}/sources` | Officer | Source movements, arithmetic and forecast |
| `POST /api/officer/pharmacies/{id}/review` | Officer | Synthetic licence review with note |
| `POST /api/officer/inspections`, `/adjustments` | Officer | Physical count or subsequent signed correction |
| `GET /api/officer/audit` | Officer | Paginated audit events |
| `GET /api/officer/reports/{csv or pdf}` | Officer | Restricted inspection exports |
| `POST /api/officer/reset` | Officer | Explicit synthetic reset |

```sh
curl 'http://localhost:8000/api/public/availability?q=Paracetamol&strength=500%20mg&form=Tablet&locality=Gomti%20Nagar&page_size=2'
```

```json
{"username":"officer.demo","password":"Officer@123"}
```

POST that JSON to `/api/auth/login`. Protected calls require `Authorization: Bearer <returned token>`. Sessions expire after four hours. Arbitrary client roles and unknown request body fields are rejected. Bounds, ownership, required notes and quantities are validated server-side; invalid operations return safe 4xx errors. Database failures return a generic 503.

## Processing and replaceable assistance interface

`backend/analysis.py` implements ledger arithmetic, a Pandas trailing 14-day mean and a descriptive variability band. At least 14 distinct sales days are required; otherwise the API returns a clear insufficient-data message. The range is not a calibrated prediction interval and must not be used as a clinical or procurement guarantee.

`QueryAdapter` and `ApprovedDocumentAdapter` are future injection points. `DeterministicDemoAdapter` is only offline substring matching against a controlled medicine catalogue. It is **not an AI model**. No OCR service is connected; no prescription/document upload is offered. No patient or inventory records are sent to an external model or data provider.

## Hosted implementation

The primary Render deployment runs the Docker/FastAPI reference with managed PostgreSQL; its health and database connection have been verified. The following describes the separate Sites deployment.

Sites hosts Worker ES modules rather than a Python process. `hosted/worker.mjs` therefore provides a **separate, working server adapter** for the same UI and API contract. It uses durable D1 storage for synthetic pharmacy aggregates, bearer sessions and audit records. The Python-generated seed in `hosted/seed.json` is shared with the reference data; it is server-only, never shipped in frontend JavaScript. Hosted mutations use an atomic version check and return 409 on an edit collision. The hosted adapter implements its deterministic trend calculation in JavaScript; the local reference uses Pandas.

The hosted adapter does not depend on this computer or a tunnel. It does not claim that the hosted runtime is FastAPI/PostgreSQL. Its D1 schema migrations are in `drizzle/`; the local relational schema and Alembic migrations are in `backend/` and `migrations/`. Do not use either demo for real patient or pharmacy records. Shared demo users can modify the synthetic dataset seen by other visitors; reset before a presentation.

Build the hosting artifact after the normal frontend build:

```sh
python -m scripts.export_seed
node scripts/build-hosted.mjs
```

`hosted/openapi.json` captures the FastAPI schema. `scripts/build-hosted.mjs` embeds only the built UI, local Swagger assets, PDFs and CSV in the Worker. No outbound fetch is used by the deployed adapter. Sites publication uses `.openai/hosting.json`, native Sites tools and the Sites source workflow. Publication credentials are never committed. The source ZIP excludes runtime databases, sessions and hosting credentials.

To test the Worker locally:

```sh
npx wrangler d1 execute DB --local --file drizzle/0000_stores.sql
npx wrangler dev --local --port 8787
```

Apply the SQL file only to a new local D1 database. Hosted migrations are applied by Sites during publication.

## Verification

```sh
python -m pytest tests -q
npm run build
npm run test:e2e
```

The E2E test expects the running application at `http://127.0.0.1:8000`, uses an isolated Chrome context, signs in using public demo credentials, and resets only synthetic data before and after the run. Chrome must be installed; alternatively set `BROWSER_PATH` to a Playwright Chromium executable. Set `BASE_URL=http://127.0.0.1:8787` to test the hosted adapter. It also writes screenshots. No personal browser profile or logged-in user session is used.

Tests cover access control, role spoofing, pharmacy ownership, public-field leakage, exact strength/form and Hindi matching, pagination, stale/expired/zero stock, all seeded ledger arithmetic, trend history, CSV preview/atomic rejection, ordinary/discrepancy inspections, adjustment history, onboarding audit, reports and reset. Browser tests cover the three user journeys, empty/validation states, Hindi, map diagram, live API, documentation, PDF download and page overflow at 320, 768, 1024 and 1440px. Reports: `artifacts/verification*.json`.

The Docker build, Alembic startup and PostgreSQL-backed application were **executed on Render**. Docker is not installed on the local delivery machine; local Alembic checks used SQLite. Manual screen reader evaluation and a formal WCAG audit have not been performed. The UI uses native labels and controls, visible focus, responsive layouts, a skip link, live notices and reduced-motion support.

To regenerate the documents after screenshots, run `node scripts/make-documents.mjs`. This creates printable HTML, PDF and page PNG previews; the script rejects content/footer overlap and page overflow. The PDF guide explains the running screens in Hindi/English with numbered labels.

## Authentication and production limits

Demonstration accounts are public/shared and are not personal identities. The Python reference uses a fixed demo salt with PBKDF2 and random, database-backed, hashed bearer sessions. The compatibility backend compares server-defined demo credentials and stores hashed random sessions in D1. Sessions are held only in React memory, not localStorage. There is no production SSO, MFA, password recovery, comprehensive abuse/rate limiting, real licence registry, tamper-evident external audit store, per-officer accountability or production security certification. CSV imports are not idempotent across deliberate replays; a completed preview is cleared in the UI to avoid accidental repeat clicks. The reference catalogue is seeded rather than editable. Map positions, licence numbers and stores are fictional.

Future pilot dependencies include government permission, approved data sources, lawful operating procedures, per-user identity, security/privacy acceptance, field validation, accessibility evaluation, operational support and measured baseline/outcome studies. These are not claimed integrations or approvals.
