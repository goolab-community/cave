@AGENTS.md

## Working notes

- Run everything through Docker Compose using the `make` targets in `docs/DEVELOPMENT.md` (`install`, `migrate`, `seed`, `run`, `test`, `lint`, `format`). Before finishing a change, `make test` and `make lint` must pass.
- If `docker` reports a socket permission error in a shell started before the user joined the `docker` group, pipe the command through `newgrp docker` (e.g. `echo "make test" | newgrp docker`) instead of falling back to local tools.
- To keep the stack running in the background, use `docker compose up -d` (`make run` stays in the foreground). Source is bind-mounted and both servers reload, so code edits need no rebuild. After changing `backend/requirements.txt` or `frontend/package.json`, run `make install`, then `docker compose up -d --renew-anon-volumes` so the web container picks up the new `node_modules`.
- Only when Docker is unavailable, run checks locally: `.venv/bin/pytest`, `.venv/bin/ruff check .`, `.venv/bin/ruff format --check .`, and in `frontend/`: `npm run lint`, `npm test`.
- After changing `backend/app/models.py`, add an Alembic migration and confirm `alembic check` reports no differences. Never edit a migration that has been committed.
- Stock quantities are exact decimals: stored as integer micro-units (`backend.app.db.Quantity`), sent as JSON strings. Do not sum or compare them as floats in the frontend; let the API compute totals.
- Search behaviour lives in `backend/app/search.py` and is unit-tested in `backend/tests/test_search.py`; add a test case for every new value, package, or text rule.
- Box URLs (`/boxes/<Box ID>`) will be printed in QR codes; keep that route and the Box ID stable.
- A project hook blocks `rm -rf`; use targeted `rm` or `rmdir` instead.

## Git

- Commit on `dev`, never directly on `master`; merging `dev` into `master` and any push happen only when the user asks.
- Before the first commit of a session, check `git config user.name` and `git config user.email`. If either looks like a default or a work identity rather than the user's, stop and ask. Earlier commits had to be rewritten because of a wrong identity.
- Never rewrite or force-push history that is already on `origin` without explicit confirmation.
