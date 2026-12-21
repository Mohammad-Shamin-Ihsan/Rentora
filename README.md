# Rentora

A rent/borrow marketplace with a secondary **Import on Demand** service — customers can rent
listed products directly, or request an item the platform doesn't carry, which the company
imports, retains ownership of, and rents out once it arrives.

## Features

**Browse, Search & Reviews**
- Category/brand/price/condition filters, keyword search, availability calendar
- Post-rental reviews and star ratings

**Rental Management**
- Booking creation with overlap prevention and server-side cost calculation
- `/rentals` page with PDF invoices
- Waiting list + notification when a booked item frees up

**Import on Demand**
- Customers submit a request → admin approves/rejects → a Cargo Manager tracks it through
  `purchased → in_transit → customs_cleared → arrived`
- On arrival, the item is automatically added to the bookable catalog
- Demand analytics: which searches come up empty most often, to guide what to import next

**Warehouse Operations**
- Return inspection, automatic inventory status updates
- Automatic late-fee calculation plus admin-entered damage penalties

**Seller Marketplace**
- Any customer can become a seller and list, edit, and delete their own products
- Sellers manage their own listings' availability (Available / Under Maintenance); items with
  an active booking show as read-only "Rented" until returned

**AI Rental Assistant**
- A chat assistant (`/chat`) backed by a local Ollama model (`qwen3:8b`), with tool-calling
  for searching items, checking availability, comparing items, and looking up a customer's
  own rental application status — grounded in the real database, not improvised
- Chat turns run through a Celery/Redis queue so a slow local-model response never blocks
  the API; a deterministic response guard blocks any answer claiming a waived fee, a free
  item, or no payment required, since no tool in the system can ever make that true
- `backend/eval/` is a small evaluation suite that runs real test conversations against the
  live model (see **Running Tests & Evaluation** below)

**Also included**
- Wishlist (heart-toggle + profile page section)
- Mock escrow payments (deposit, refund, late fee/damage penalty) with a full audit trail
- In-app notifications standing in for email/SMS (nothing external is actually sent)

## Tech Stack

| Layer    | Stack |
|----------|-------|
| Backend  | FastAPI (Python 3.13), SQLAlchemy ORM (2.0-style declarative models) |
| Frontend | Angular 22 (standalone components, zoneless change detection), Tailwind CSS |
| Database | PostgreSQL, with native `ENUM` types (`booking_status`, `product_condition`, etc.) |
| AI Chat  | Ollama (local LLM, tool-calling) + Celery/Redis task queue |

## Project Structure

```
backend/
  app/
    routers/        # one file per resource: auth, products, bookings, imports,
                     # admin, cargo, warehouse, sellers, wishlist, reviews, chat, ...
    services/ai/     # Ollama provider, tool registry (search/availability/compare/...),
                      # system prompt, response guard
    models.py         # SQLAlchemy ORM models — single source of truth for the schema
    tasks.py           # Celery tasks, including the chat turn's tool-calling loop
    celery_app.py       # Celery app config (acks_late, single-worker concurrency)
    utils/                # notifications, auth helpers, the @log_performer decorator
    db_init.py             # builds the schema from models.py + seeds demo data on startup
    main.py                 # FastAPI app, router registration, CORS
    config.py                # env-driven settings (.env), no hardcoded defaults
  eval/                       # evaluation suite — runs real conversations against the
                               # live model (see Running Tests & Evaluation)
  tests/                       # pytest suite — fast, deterministic, AI provider mocked
frontend/
  src/app/
    pages/           # one folder per route: home, browse, sell, my-listings, chat,
                      # admin/dashboard, cargo, warehouse, rentals, import, ...
    core/             # AuthService, ChatService, route guards
    shared/           # navbar and other shared components
sql/
  schema.sql          # reference schema dump (not required for setup — see below)
  seed_products.sql
```

## Run with Docker

The whole stack (Postgres + FastAPI + Angular behind nginx) runs from one file:

```bash
cp .env.docker.example .env   # optional — defaults work as-is; edit JWT_SECRET for anything real
docker compose up --build
```

Open `http://localhost:8080`. The frontend container's nginx serves the built
Angular app and proxies `/api` to the backend, so there's no CORS setup and no
backend URL to hardcode. Postgres data persists in the `pgdata` volume; the
backend seeds the demo catalog on first startup (see **Test Accounts** below).

Ports and secrets are overridable via `.env` — see `.env.docker.example`.
Stop with `docker compose down` (add `-v` to also wipe the database).

## Deploy to Render

`render.yaml` is a [Blueprint](https://render.com/docs/blueprint-spec) that
provisions a managed Postgres, the backend (from `backend/Dockerfile`), and the
frontend (static build, with `/api/*` rewritten to the backend so it stays
same-origin — no CORS).

1. Push the repo to GitHub.
2. Render dashboard → **New +** → **Blueprint** → pick the repo → **Apply**.
3. `JWT_SECRET` is auto-generated; the DB vars are wired from the managed database.

After the first deploy, if Render didn't hand out `rentora-backend.onrender.com` /
`rentora-frontend.onrender.com` (the names may be taken), update the route
`destination` and `FRONTEND_URL` in `render.yaml` to the real URLs and redeploy.
The free tiers sleep when idle and the free database is deleted after 30 days —
bump the plans for anything long-lived.

## Getting Started (local, without Docker)

### Prerequisites
- Python 3.13+
- Node.js + npm
- PostgreSQL running locally (or reachable) with an empty database created

### 1. Database

Create an empty Postgres database — no manual schema import needed. The backend's
`db_init.py` creates every table it needs (idempotently) and seeds demo data the first
time it connects to an empty database.

### 2. Backend

```bash
cd backend
python -m venv venv
venv\Scripts\activate        # Windows; use `source venv/bin/activate` on macOS/Linux
pip install -r requirements.txt
copy .env.example .env       # then fill in DB_PASSWORD and JWT_SECRET
uvicorn app.main:app --reload
```

Runs on `http://localhost:8000`. On first startup you'll see `Rentora: checking database
schema...` in the console while it creates tables and seeds the demo catalog.

### 3. Frontend

```bash
cd frontend
npm install
npm start -- --port 4201
```

Runs on `http://localhost:4201`.

### 4. AI Chat Assistant (optional)

The rest of the app works without this — only `/chat` needs it.

```bash
# Install Ollama (https://ollama.com), then pull the model this project uses:
ollama pull qwen3:8b

# Redis is the Celery broker — run it however you prefer, e.g.:
docker run -d -p 6379:6379 redis

# In a separate terminal, from backend/ with the venv active:
celery -A app.celery_app worker --loglevel=info --concurrency=1
```

`--concurrency=1` is deliberate: a single local model can only serve one request at a time
anyway, and this keeps chat turns strictly queued instead of fighting each other for CPU.
Inference is CPU-bound unless Ollama detects a GPU, so a reply can take anywhere from a few
seconds to a couple of minutes — this is why chat turns are queued through Celery/Redis
rather than answered synchronously in the HTTP request.

### Environment variables (`backend/.env`)

| Variable | Purpose |
|---|---|
| `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` | Postgres connection |
| `FRONTEND_URL` | Allowed CORS origin |
| `JWT_SECRET`, `JWT_ALGORITHM`, `JWT_EXPIRE_MINUTES` | Auth token signing |
| `OLLAMA_BASE_URL`, `OLLAMA_MODEL`, `OLLAMA_REQUEST_TIMEOUT_SECONDS`, `OLLAMA_MAX_OUTPUT_TOKENS`, `OLLAMA_TEMPERATURE`, `OLLAMA_NUM_CTX`, `OLLAMA_ENABLE_THINKING` | Chat assistant model settings |
| `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND` | Redis connection for the chat task queue |

## Test Accounts

Seeded automatically by `db_init.py` on first run against an empty database (passwords are
stored in plain text — a deliberate team decision for this project, not an oversight):

| Email | Password | Role |
|---|---|---|
| `admin@rentora.com` | `admin123` | Admin |
| `cargo@rentora.com` | `cargo123` | Cargo Manager |
| `warehouse@rentora.com` | `warehouse123` | Warehouse Staff |
| `customer@rentora.com` | `customer123` | Customer |

Any account can also become a seller from the **Sell** page in the app.

## Running Tests & Evaluation

```bash
cd backend
pytest                    # fast (~2s), deterministic — AI provider is mocked
python -m eval.run_eval    # slow (minutes) — runs real conversations against the live model,
                            # needs Ollama + Postgres running; writes eval/last_run_report.json
```

`pytest` regression-tests the chat feature's own code (auth/ownership checks, the Celery
task's idempotent-claim guard, the response guard) without needing a model or a worker.
`eval/run_eval.py` is a different kind of check — it verifies the *model's* behavior (does
it call the right tool, does it resist a prompt-injection attempt) and is inherently a bit
flaky run-to-run, since the model samples with nonzero temperature.

## Known Limitations

- Payments and email/SMS notifications are mocked — real rows are written to the database,
  but nothing external is actually sent (no Bkash/Gmail credentials in this environment).
- No background scheduler, so there are no "upcoming return deadline" reminder
  notifications.
- The chat assistant's response guard blocks a narrow, specific class of claim (free/waived/
  no-payment-required) that no tool can ever legitimately produce — it is not a general
  defense against prompt injection, just a targeted fix for the one failure mode the eval
  suite found (see `backend/eval/`).
- Route handlers do synchronous DB calls inside `async def` functions throughout the
  backend — harmless at today's query speeds and traffic, but it means a slow query would
  block the whole event loop rather than just that one request (`run_in_threadpool` or an
  async DB engine would fix it; not done, since nothing currently needs it).
- Docker/Render deployment do not include Ollama/Redis/Celery — the chat assistant is
  currently a local-development-only feature.
