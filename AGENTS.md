# Repository Guidelines

## Project status

This repository is in planning. The `README.md` is the source of requirements, milestones, and acceptance tests; there is no application source, package manifest, or build/test configuration yet.

Do not invent framework layout or commands until implementation tooling is added.

## Domain model

Use the terminology in `README.md`:

- **Item**: catalogue identity, category, aliases, specifications, and stock unit.
- **Room, Rack, Shelf**: physical hierarchy; a Rack owns its Room coordinates.
- **Box**: permanent ID and URL, label description, and current Shelf.
- **Stock entry**: Item, Box, optional compartment, and quantity in the Item's stock unit.

Preserve these invariants:

- One Item can have stock in multiple Boxes; one Box can contain multiple Items.
- Catalogue totals are sums of Stock entry quantities.
- Store quantity on Stock entries, not Items.
- Use atomic database operations for stock adjustments and reject withdrawals exceeding available quantity.
- Derive a Box's resolved location through Shelf and Rack; store Rack coordinates once.
- Never change a Box's permanent ID or printed URL when it moves or its contents change.

## Implementation conventions

- Align work with the three milestone acceptance tests in `README.md`.
- For variant search, distinguish value, tolerance, package, manufacturer part number, and other relevant specifications.
- Add a persistent, lab-reachable hostname before any production QR labels are printed.
- Keep the desktop and phone workflows usable against the same API and database.
- Before implementation, document and use standard package scripts or task commands for build, run, test, lint, and format work.
- Record significant domain terms in `GLOSSARY.md` only when they are stable enough to need canonical definitions.
- Use `docs/adr/` only for significant, hard-to-reverse architectural decisions with real trade-offs.

## Validation

At minimum, verify the acceptance behavior from `README.md`:

1. Variant-aware search with split stock across Boxes.
2. Stable QR box URLs, desktop/mobile updates, and physical box moves.
3. Room-plan rack movement reflected by all resolved Box locations.

## Repository conventions

- Commit subjects follow Semantic Commit format: `type(scope): subject`.
- Types: `feat`, `fix`, `docs`, `style`, `refactor`, `test`, or `chore`.
- Preserve any existing destructive-command safeguards.
