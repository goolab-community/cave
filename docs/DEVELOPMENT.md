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
| `backend/app/routers/`         | API endpoints: catalogue, locations, stock, search          |
| `backend/seed.py`              | Milestone 1 acceptance data                                 |
| `frontend/src/pages/`          | Search, Catalogue, Item, Item form, Locations, Box pages    |
| `frontend/src/components.tsx`  | Receive/use, stock assignment, Box picker, inline rename    |
| `frontend/src/image.ts`        | Shrinks Item Images before upload; reads dropped pictures   |
