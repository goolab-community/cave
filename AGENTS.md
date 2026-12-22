# Repository Guidelines

## Project status

- **Milestone 1 (catalogue one shelf)**: implemented and awaiting lab acceptance. FastAPI + SQLAlchemy + Alembic on SQLite in `backend/`, React + TypeScript (Vite) in `frontend/`, one versioned API at `/api/v1`. Since then: Item datasheet and marketplace links; one small Item Image per Item; a Category tree of up to three levels; Category, Compartment, and Box removal; level icons and clickable location trails; placing a new Item in several Boxes (each with its own quantity) as it is created; filling the New Item form from an LCSC product page, with optional AI matching (Claude API) to existing Categories, stock units, and specification names.
- **Milestone 2 (labels on boxes)**: groundwork only. The stable Box page (`/boxes/<Box ID>`), box moves, receive/use from the Box page, and Box removal/restore exist; printable QR labels and a persistent lab hostname do not.
- **Milestone 3 (room plan)**: not started. `Rack` and `Room` have no coordinates, origin, or axes yet.

`README.md` is the source of requirements, milestones, and acceptance tests. `docs/IMPLEMENTATION_PLAN.md` holds the milestone breakdown, `docs/DEVELOPMENT.md` the commands and a code map, `GLOSSARY.md` the canonical domain terms, and `docs/adr/` the architectural decisions.

## Commands

Run everything through the `make` targets in `docs/DEVELOPMENT.md`: `install`, `migrate`, `seed`, `run`, `down`, `test`, `lint`, `format`, `backup`. They run inside Docker Compose. `make test` and `make lint` must pass before a change is finished. Add any new task to the `Makefile` and document it in `docs/DEVELOPMENT.md`.

Schema changes go through Alembic migrations: change `backend/app/models.py`, autogenerate a migration, review it, and confirm `alembic check` reports no differences. Never edit a committed migration.

## Domain model

Use the terminology in `README.md` and `GLOSSARY.md`:

- **Item**: catalogue identity, category, aliases, optional free-text description (not searched), specifications, optional manufacturer part number, Datasheet Link, up to three Marketplace Links, an optional Item Image, and stock unit. Links are stored on the Item, not on Boxes or Compartments, and must be `http(s)` URLs.
- **Room, Rack, Shelf**: physical hierarchy; a Rack owns its Room coordinates (Milestone 3).
- **Category**: a maintained tree, at most three levels deep; an Item has at most one, at any level.
- **Box**: permanent Box ID and URL, label description, Mixed Box flag, optional Compartments, current Shelf, and `removed_at` when it is a Removed Box.
- **Compartment**: a named slot in one Box (uppercase name, unique within the Box); one Compartment can hold several Items.
- **Stock entry**: Item, Box, optional Compartment, and quantity in the Item's stock unit. Every change is recorded as a **Stock Adjustment**.

Preserve these invariants:

- One Item can have stock in multiple Boxes; one Box can contain multiple Items.
- Store quantity on Stock entries, not Items; catalogue totals are sums of Stock entry quantities, computed by the API.
- Quantities are exact decimals, stored as integer micro-units (`backend.app.db.Quantity`) and sent as JSON strings. Count units accept whole numbers only.
- Apply stock adjustments as one atomic conditional update and reject withdrawals exceeding available quantity.
- Create Stock entries only through `services.place_item`, which checks the Item, Box, Compartment, and quantity and records the "Initial stock" Stock Adjustment. `POST /stock-entries` and `POST /items` (optional `placements`, at most `MAX_INITIAL_PLACEMENTS`) both use it; a new Item and its placements are created in one transaction, so any rejected or duplicate placement creates nothing.
- Keep zero-quantity Stock entries: they stay searchable and linkable as Zero-Stock Placements.
- Archive Items that have stock or adjustment history instead of deleting them.
- Derive a Box's resolved location through Shelf and Rack; store Rack coordinates once.
- Never change a Box's permanent ID or printed URL (`/boxes/<Box ID>`) when it moves or its contents change.
- Never delete a Box or reuse its ID. Removing a Box sets `removed_at` (only when it holds no stock); a removed Box is hidden from the location tree, pickers, search, and Item placements, and rejects changes until restored. A Box ID can be set manually only at creation, and only if unused.
- A Compartment can be renamed freely (placements reference it by id) but removed only if no Stock entry has ever used it, so adjustment history is never lost.
- A Category has at most one parent and the tree is at most three levels deep (`MAX_CATEGORY_DEPTH`). Names are unique, case-insensitively, among siblings and along each branch. Moves must keep the moved subtree within the depth limit and never place a Category inside itself. The rules live in `backend/app/categories.py`.
- An Item has at most one Item Image, stored in `item_images` and deleted with the Item. The browser shrinks it (`frontend/src/image.ts`); the API only checks its signature (WebP, JPEG, PNG) and size (`MAX_IMAGE_BYTES`). Its bytes are a deferred column, so Item queries never load them; clients use the versioned `image_url`, which changes with the image and is served as immutable. An image dragged in from another site is downloaded by `POST /images/fetch` (http(s) only, image types except SVG, redirects only to http(s)), then shrunk and uploaded like any other.
- Marketplace product pages are read by `backend/app/parsers/`, one module per website, each returning a `ParsedProduct` in the site's own terms (`POST /product-pages/parse`; nothing is stored). The API downloads pages only from hosts a parser lists, and redirects may not leave that site; sites that block downloads (`fetchable=False`) need the saved page's HTML. Each parser is tested against trimmed real pages in `backend/tests/fixtures/product_pages/`, never the network.
- "Fill from a product page" on the New Item form (`POST /product-pages/draft`) turns a parsed page into a draft Item, matched by AI in `backend/app/matching.py`: the model (Claude Haiku 5.5 by default) may only pick an existing Category and stock unit, is steered to reuse existing specification names, and returns a structured output; the API discards invalid choices and cuts values to Item limits. Part number, links, and datasheet come from the parser, not the model. Nothing is saved: the user reviews the form. Every AI call is recorded in `ai_requests` and counts toward `AI_DAILY_LIMIT` and `AI_MONTHLY_BUDGET_USD` (UTC days and months); without `ANTHROPIC_API_KEY`, past a limit, or when a call fails, the draft keeps the page's own names. Tests replace `matching.call_model` and never call the API.
- Deleting a Category never deletes Items; its Items become Uncategorised and its subcategories move up one level (rejected if that would duplicate a sibling name). Warn with the usage list (`GET /categories/{id}/usage`) first.

## Implementation conventions

- Align work with the three milestone acceptance tests in `README.md`.
- For variant search, distinguish value, tolerance, package, manufacturer part number, and other relevant specifications. Search rules live in `backend/app/search.py`; add a case to `backend/tests/test_search.py` for every new value, package, or text rule.
- Add a persistent, lab-reachable hostname before any production QR labels are printed.
- The app has no authentication and `POST /images/fetch` downloads any http(s) address for the caller, so serve it only on the trusted lab network. `POST /product-pages/draft` also spends the AI budget for any caller.
- Add a marketplace as one module in `backend/app/parsers/` with a `Site` (name, hosts, `fetchable`, `parse`) listed in `SITES`, plus a trimmed real page in `backend/tests/fixtures/product_pages/` and tests. Never work around a site's bot protection; mark such sites `fetchable=False`.
- Keep AI matching cheap and bounded: one structured-output request per fill, low effort, the catalogue context capped (`MAX_SPEC_NAMES`, `MAX_EXAMPLE_ITEMS`, `MAX_PAGE_ATTRIBUTES`), and every call recorded before the limits are checked again. Add a price to `PRICES_PER_MTOK` when allowing another model. The API key lives only in `.env` (`ANTHROPIC_API_KEY`), read by the SDK from the environment; never send it to the browser, store it, or log it.
- Keep the desktop and phone workflows usable against the same API and database.
- Record significant domain terms in `GLOSSARY.md` only when they are stable enough to need canonical definitions.
- Use `docs/adr/` only for significant, hard-to-reverse architectural decisions with real trade-offs.

## UI conventions

Keep new screens consistent with the shared pieces in `frontend/src/components.tsx` and `frontend/src/styles.css`:

- Row actions (rename, remove) are `IconButton`s on the right of the row, with the label as tooltip and accessible name. When an action is not allowed, keep it visible with `unavailable` and a tooltip saying why, rather than hiding it.
- Mark Room, Rack, and Shelf names with `LevelIcon`, and show a Box's location with `LocationTrail`; its steps link to `/locations?focus=<level>-<id>`. Pass `linked={false}` inside another link, because links cannot nest.
- Confirm destructive actions inline next to the record (warning notice plus buttons), listing what is affected, rather than only a browser dialog.
- Offer "+ New …" inside the relevant dropdown instead of a separate add field. For an add form that opens on demand (such as a subcategory under a tree row), pass `onCancel` to `AddByName`: it takes focus and closes on Cancel or Escape.
- Offer Box choices with `BoxOptions` (active Boxes grouped by Shelf); pass `isTaken` to disable Boxes already used elsewhere in the same form.
- Show a Category by its full path with `categoryLabel` (`Passives › Resistors › SMD`), and offer parent choices with `categoryParentChoices` so a move never lands inside itself or past the depth limit.
- "Fill from a product page" (`frontend/src/pages/ProductFill.tsx`) appears only on the New Item form. It replaces the fields with the draft, keeps the user's Category and stock unit when the draft has none, adds the marketplace link to the first free row (`mergeLinks`), and always says whether AI was used and why not.
- Show an Item's picture with `ItemThumb` (pass its `image_url`); without one it renders a same-size placeholder so rows stay aligned. It is decorative (`alt=""`) next to the Item name; pass `alt` where it stands alone. Pictures are added, replaced, dropped, or removed only on the Item page.
- Tooltips come from any element's `data-tooltip`. Buttons have hover, press, and focus feedback that respects reduced motion.

## Validation

Run `make test` and `make lint`. Beyond that, verify the acceptance behavior from `README.md` for each milestone that is implemented:

1. Variant-aware search with split stock across Boxes (`make seed` loads this data).
2. Stable QR box URLs, desktop/mobile updates, and physical box moves.
3. Room-plan rack movement reflected by all resolved Box locations.

## Repository conventions

- Work on `dev`; `master` is updated only by merging `dev`.
- Commit subjects follow Semantic Commit format: `type(scope): subject`.
- Types: `feat`, `fix`, `docs`, `style`, `refactor`, `test`, or `chore`.
- Preserve any existing destructive-command safeguards.
