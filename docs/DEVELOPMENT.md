# Development

The app is a FastAPI backend (`backend/`) and a React + TypeScript frontend (`frontend/`) sharing one versioned REST API at `/api/v1`. Both run under Docker Compose. The SQLite database stays on the host at `./data/cave.db` and is bind-mounted into the API container ([ADR 0001](adr/0001-local-sqlite-host-persistence.md)).

## Standard commands

| Command        | What it does                                                         |
| -------------- | -------------------------------------------------------------------- |
| `make install` | Build the API and web images                                         |
| `make migrate` | Apply Alembic migrations to `./data/cave.db`                         |
| `make seed`    | Load development seed data (runs once; skipped if locations exist)   |
| `make run`     | Start the API on `:8000` and the web UI on `:5173`                   |
| `make down`    | Stop all services                                                    |
| `make test`    | Run backend (pytest) and frontend (Vitest) tests                     |
| `make lint`    | Ruff lint and format check, TypeScript type check, Prettier check    |
| `make format`  | Apply Ruff fixes and formatting, and Prettier                        |
| `make backup`  | Stop the API and copy the database to `./data/backups/`             |

First start:

```sh
make install
make migrate
make seed
make run
```

Open `http://localhost:5173`. Interactive API docs are at `http://localhost:8000/docs`.

## Phones on the lab network

The web container listens on all interfaces, and the Vite dev server proxies `/api` to the API container, so a phone only needs `http://<host-ip-or-name>:5173`. Phone and desktop use the same API and database.

Before printing production QR labels (Milestone 2), assign the host a persistent lab-reachable hostname; Box URLs (`/boxes/<Box ID>`) are designed to stay stable.

## Running without Docker

Requires Python 3.12+ and Node 22.12+.

```sh
python -m venv .venv && .venv/bin/pip install -r backend/requirements.txt
.venv/bin/alembic upgrade head
.venv/bin/python -m backend.seed
.venv/bin/uvicorn backend.app.main:app --reload

cd frontend && npm ci && npm run dev   # proxies /api to http://localhost:8000
```

Tests and checks: `.venv/bin/pytest`, `.venv/bin/ruff check .`, and in `frontend/`: `npm test`, `npm run lint`.

## Database changes

Change `backend/app/models.py`, then generate and review a migration:

```sh
docker compose run --rm api alembic revision --autogenerate -m "describe the change"
docker compose run --rm api alembic check   # models and migrations agree
```

Migrations use Alembic batch mode so SQLite tables can be altered. Quantities are stored as integer micro-units (`backend.app.db.Quantity`), which keeps sums and the atomic stock-adjustment update exact.

## AI matching (Fill from a product page)

The New Item form can fill itself from an LCSC product link. Without a key, it copies the page's facts under LCSC's own field names. With a Claude API key, Claude Haiku 5.5 matches them to this catalogue: an existing Category and stock unit, the specification names already in use, and a name and aliases in the catalogue's style.

1. Create an API key at https://platform.claude.com (Settings > API keys).
2. Copy `.env.example` to `.env` (git ignores it), run `chmod 600 .env`, and set `ANTHROPIC_API_KEY`.
3. Restart the API: `docker compose up -d api`. The New Item form then shows today's requests and this month's spending.

Each fill is one request of about 2,000 input and 300 output tokens, roughly $0.0004 with Claude Haiku 5.5. The API stops calling the model after `AI_DAILY_LIMIT` requests a day (default 100) or once `AI_MONTHLY_BUDGET_USD` is spent in a month (default $1.00), counting in UTC; the form then fills without AI. `GET /api/v1/ai/usage` and the form show what is used. `AI_MODEL` selects another model; its cost is counted from the prices in `backend/app/matching.py`.

| Variable                | Default            | Meaning                                         |
| ----------------------- | ------------------ | ----------------------------------------------- |
| `ANTHROPIC_API_KEY`     | empty (AI off)     | Claude API key, read by the SDK in the API container |
| `AI_MODEL`              | `claude-haiku-5-5` | Model used for matching                         |
| `AI_DAILY_LIMIT`        | `100`              | Requests per UTC day                            |
| `AI_MONTHLY_BUDGET_USD` | `1.00`             | Spending per UTC month, in US dollars           |

API endpoints: `GET /product-pages/sites` (supported marketplaces), `POST /product-pages/parse` (a page's clean specification table), `POST /product-pages/draft` (a New Item draft, matched by AI when available), and `GET /ai/usage`. Each request is recorded in the `ai_requests` table.

### Adding a marketplace

Write `backend/app/parsers/<site>.py` with a `parse(html, url)` that returns a `ParsedProduct`, define its `Site` (hosts it handles, and `fetchable=False` if the site blocks downloads, so its saved HTML must be sent), and add it to `SITES` in `backend/app/parsers/__init__.py`. Save one or more trimmed real pages in `backend/tests/fixtures/product_pages/` and test against them; tests never use the network.

## Backup

Copy the database only while the API is stopped so the copy is consistent:

```sh
make backup        # stops the API, writes ./data/backups/cave-<timestamp>.db
make run
```

To restore, stop the API and copy a backup over `./data/cave.db`.

## Code map

| Path                           | Contents                                                    |
| ------------------------------ | ----------------------------------------------------------- |
| `backend/app/models.py`        | SQLAlchemy models for the domain terms in `GLOSSARY.md`     |
| `backend/app/search.py`        | Query parsing: engineering values, packages, free text      |
| `backend/app/categories.py`    | Category tree rules: depth limit, unique names, moves       |
| `backend/app/services.py`      | Quantity rules, placements, atomic adjustments, Box IDs, serializers |
| `backend/app/images.py`        | Item Image formats, size limit, URL, fetching dragged links |
| `backend/app/parsers/`         | One parser per marketplace (LCSC): product page to clean specs table |
| `backend/app/matching.py`      | AI matching of a parsed page to Item fields; daily and monthly limits |
| `backend/app/routers/`         | API endpoints: catalogue, locations, stock, search, product pages |
| `backend/seed.py`              | Milestone 1 acceptance data                                 |
| `frontend/src/pages/`          | Search, Catalogue, Item, Item form (with Fill from a product page), Locations, Box pages |
| `backend/tests/fixtures/product_pages/` | Trimmed real marketplace pages for parser tests |
| `frontend/src/components.tsx`  | Receive/use, stock assignment, Box picker, inline rename    |
| `frontend/src/image.ts`        | Shrinks Item Images before upload; reads dropped pictures   |
