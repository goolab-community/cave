# Electronics Lab Inventory

A responsive web application for cataloguing electronic components, tools, and materials and finding them on the shelf. At a desktop, search for a part and see exactly where to pick it up. At the shelf, scan a box with a phone to see what it contains and update the quantity.

**Project status** — Milestone 1 implemented and awaiting lab acceptance. The milestones below define the implementation and how to verify each release in the lab.

Beyond Milestone 1, the app can also:

- store a datasheet link and up to three named marketplace links on each Item;
- keep a free-text description on each Item, shown on its page;
- attach one small picture to each Item (taken with the phone camera, chosen from a file, or dragged onto the Item page from the desktop or another browser tab; shrunk in the browser and stored in the database), shown on the Item page, in search results and the catalogue list, and in Box contents;
- nest Categories up to three levels deep (for example Passives › Resistors › SMD) and add, move, and rename them on the Catalogue page; Items show their full Category path, filtering by a Category includes its subcategories, and search matches every level;
- rename and remove Compartments, remove Categories (their Items become Uncategorised and their subcategories move up a level, after a warning that lists both), and remove and restore Boxes;
- mark Room, Rack, and Shelf names with icons; each step of a Box's location links up to that place on the Locations page;
- place a new Item in several Boxes (and Compartments) while creating it, each with its own quantity, so stock already split over boxes is entered in one step;
- fill the New Item form from an LCSC product link: the server reads the page (part number, manufacturer, datasheet, marketplace link, specifications) and, with a Claude API key, matches it to this catalogue's Categories, stock units, and specification names. Nothing is saved until you check the form and create the Item. AI use stops after 100 requests a day or $1.00 a month (both adjustable); without a key the form is filled under LCSC's own field names.

## Running it

Requires Docker with the Compose plugin and `make`. Your user must be able to run `docker` without `sudo`. On Linux, add yourself to the `docker` group once, then log out and back in:

```sh
sudo usermod -aG docker "$USER"
docker ps   # should work without sudo
```

```sh
make install   # build the API and web images
make migrate   # create or upgrade the database at ./data/cave.db
make seed      # optional: load sample data for the Milestone 1 acceptance test
cp .env.example .env   # optional: add a Claude API key for AI matching (see below)
make run       # start the API and web UI; Ctrl+C to stop
```

Then open:

- Web UI: http://localhost:5173
- From a phone on the same network: `http://<this-computer's-IP-or-hostname>:5173`. The web server listens on all interfaces and accepts any hostname. If a firewall such as ufw is active, allow port 5173 from the local network.
- API docs: http://localhost:8000/docs

After pulling new code, run `make install` and `make migrate` again (take a `make backup` first).

AI matching on the New Item form needs a Claude API key from https://platform.claude.com. Put it in `.env` as `ANTHROPIC_API_KEY=…` (git ignores `.env`; keep it readable only by you with `chmod 600 .env`), then restart the API with `docker compose up -d api`. Each fill sends the product's details and your Category, stock unit, and specification names to the Claude API. See [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md#ai-matching-fill-from-a-product-page) for limits and costs.

To run it in the background instead, use `docker compose up -d`, and stop it with `make down`. The inventory data, including Item pictures, lives in `./data/cave.db` on the host, so it survives container restarts. Use `make backup` to copy it safely.

The app has no login, and to accept a picture dragged in from another site the server downloads that address itself. Anyone who can reach it can also spend the AI budget. Run it only on a trusted lab network, not on the public internet.

Run the checks with `make test` and `make lint`. See [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) for all commands, database migrations, and running without Docker.

## Contributing

- Work on the `dev` branch. `master` holds reviewed, working releases and is updated by merging `dev`.
- Before committing, check that `git config user.name` and `git config user.email` show the identity you want on the commit.
- Write commit subjects in Semantic Commit format: `type(scope): subject`, where type is `feat`, `fix`, `docs`, `style`, `refactor`, `test`, or `chore`.
- `make test` and `make lint` must pass before you commit.

## What a lookup should look like

Suppose a schematic calls for a 10 kΩ resistor in an 0805 package. Searching for `10k 0805` should return a matching catalogue entry and a result like this:

| Item                       | Available | Where to find it                                          |
| -------------------------- | --------- | --------------------------------------------------------- |
| 10 kΩ resistor · 1% · 0805 | 84 pieces | Main lab → rack R2 → shelf S3 → box B017 → compartment C4 |

Selecting the result should highlight rack R2 on the room plan. Standing at the rack, you can read **B017 · SMD resistors** on the printed label. Scanning it should open the box contents. Select C4, record four pieces used, and the next search should show 80 pieces there.

## Three delivery milestones

### 1. Catalogue one shelf

Deliver a desktop and mobile catalogue that can replace a handwritten stock list for one real shelf. Support adding, editing, and searching items, assigning them to a shelf and box, and recording quantities in the appropriate unit. Capture the fields that distinguish similar parts, such as value, tolerance, package, and manufacturer part number where available. Let one item occupy several boxes and one box contain several items.

**Acceptance test** — Enter a 10 kΩ resistor in both 0603 and 0805 packages, a multimeter counted in pieces, and hookup wire measured in metres. Split the 0805 stock across two boxes. Reload on a phone and search for `10k 0805`. Both box IDs and their individual quantities should appear under the same item, and the 0603 variant should be excluded.

### 2. Put the catalogue on the boxes

Generate a printable monochrome label for each box with a QR code, a legible box ID, and a short description. Encode a stable box URL so moving the box or changing its contents preserves the printed label. A phone camera scan should open the box directly in the browser. From there, select an item to inspect its details, receive stock, or record usage. Keep manual box-ID lookup available for damaged labels.

**Acceptance test** — Print a label at the intended physical size, attach it to a mixed box, and scan it with a phone on the lab network. Select a resistor, record four pieces used, and verify the new count from a desktop. Move the box to a second shelf in the app and scan the original label again. It should show the same box, its new shelf, and the updated count.

### 3. Find stock from the room plan

Add a room-plan editor. Choose a fixed room corner as the origin, define the axis directions, and place each rack at its measured x/y position in metres. Give shelves visible IDs matching the physical labels. A search result should highlight the rack and list the shelf, box, and optional compartment. When stock is split, show each location with its own quantity so the user can choose where to pick it up.

**Acceptance test** — Give someone unfamiliar with the lab a part number and a phone. They should be able to search, select a location with stock, walk to the highlighted rack, identify the correct shelf and box, and confirm the part by scanning its label. Move the rack marker once and verify that every box on that rack resolves to the updated coordinates.

## Implementation

React with TypeScript (Vite) and FastAPI run together under Docker Compose, with one versioned API (`/api/v1`) and one database shared by the desktop and phone clients. Local development uses SQLite stored on the host at `./data/cave.db`, with the schema managed by Alembic. PostgreSQL remains an option for production ([ADR 0001](docs/adr/0001-local-sqlite-host-persistence.md)). Choose a persistent lab hostname reachable from phones before printing the first production labels.

| Record            | What it owns                                                                                        |
| ----------------- | --------------------------------------------------------------------------------------------------- |
| Item              | Catalogue identity, category, searchable name and aliases, description, technical specifications, stock unit, datasheet link, up to three marketplace links, and an optional picture |
| AI request        | One call to the AI model for a New Item draft: tokens and cost, counted against the daily limit and monthly budget |
| Room, rack, shelf | Physical hierarchy. Each rack owns its room coordinates. Each shelf belongs to a rack.                                                               |
| Box               | Permanent ID used in its URL and QR code, editable label description, compartments, and current shelf                                               |
| Stock entry       | Item, box, optional compartment, and quantity expressed in the item's stock unit                                                                     |

Keep the quantity on the stock entry so using parts from one box changes only that box. Calculate the catalogue total by summing entries for the same item. Apply each adjustment atomically in the database and reject withdrawals larger than the available quantity. Store rack coordinates once and derive each box's displayed location through its shelf. This keeps both search results and printed labels useful as the lab is rearranged.

A box is never deleted, because its ID is printed on its label. Removing an empty box retires it instead: it leaves locations and search, keeps its ID and history, and an old label still opens a page that says it was removed and offers Restore. Its ID is never given to another box.
