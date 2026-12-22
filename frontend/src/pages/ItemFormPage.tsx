import { type FormEvent, useEffect, useState } from "react";

import {
  api,
  type Category,
  type Item,
  type ItemCreateInput,
  type ItemDetail,
  type ItemInput,
  MAX_MARKETPLACE_LINKS,
  type MarketplaceLink,
  type ProductDraft,
  type RoomTree,
  type Specification,
  type StockUnit,
  useApi,
} from "../api";
import { BoxOptions, boxesFromTree, IconButton, Status, useAction } from "../components";
import {
  categoryLabel,
  categoryParentChoices,
  isWebUrl,
  linkHost,
  mergeLinks,
  quantityError,
  quantityInputProps,
} from "../format";
import { Link, navigate } from "../router";
import { ProductFill } from "./ProductFill";

const SUGGESTED_SPECS = ["Value", "Tolerance", "Package"];
const NEW_CATEGORY = "new";

/** A Box row in the New Item form; rows left without a Box are ignored. */
interface PlacementDraft {
  key: number;
  boxId: string;
  compartmentId: string;
  quantity: string;
}

let nextDraftKey = 0;
function emptyPlacement(): PlacementDraft {
  return { key: nextDraftKey++, boxId: "", compartmentId: "", quantity: "" };
}

export function ItemFormPage({ id }: { id?: string }) {
  const existing = useApi<ItemDetail>(id ? `/items/${id}` : null);
  const categories = useApi<Category[]>("/categories");
  const units = useApi<StockUnit[]>("/stock-units");

  if (id && !existing.data) return <Status loading={existing.loading} error={existing.error} />;
  // Only the first load replaces the form: reloading after "+ New category…" or
  // "Add a stock unit" must keep the form mounted, or everything typed is lost.
  const loaded = Boolean(categories.data && units.data);
  return (
    <Status loading={!loaded} error={loaded ? undefined : (categories.error ?? units.error)}>
      {categories.data && units.data && (
        <ItemForm
          item={existing.data}
          categories={categories.data}
          units={units.data}
          onCategoryAdded={categories.reload}
          onUnitAdded={units.reload}
        />
      )}
    </Status>
  );
}

function ItemForm({
  item,
  categories,
  units,
  onCategoryAdded,
  onUnitAdded,
}: {
  item?: ItemDetail;
  categories: Category[];
  units: StockUnit[];
  onCategoryAdded: () => void;
  onUnitAdded: () => void;
}) {
  const [name, setName] = useState(item?.name ?? "");
  const [mpn, setMpn] = useState(item?.manufacturer_part_number ?? "");
  const [description, setDescription] = useState(item?.description ?? "");
  const [categoryId, setCategoryId] = useState(item?.category ? String(item.category.id) : "");
  const defaultUnit = units.find((unit) => !unit.continuous) ?? units[0];
  const [unitId, setUnitId] = useState(String(item?.stock_unit.id ?? defaultUnit?.id ?? ""));
  const [aliases, setAliases] = useState((item?.aliases ?? []).join("\n"));
  const [specs, setSpecs] = useState<Specification[]>(
    item?.specifications.length
      ? item.specifications
      : SUGGESTED_SPECS.map((spec) => ({ name: spec, value: "" })),
  );
  const [datasheet, setDatasheet] = useState(item?.datasheet_url ?? "");
  // Always show all three marketplace rows; empty rows are dropped on save.
  const [links, setLinks] = useState<MarketplaceLink[]>(() =>
    Array.from(
      { length: MAX_MARKETPLACE_LINKS },
      (_, i) => item?.marketplace_links[i] ?? { name: "", url: "" },
    ),
  );
  const [placements, setPlacements] = useState<PlacementDraft[]>(() => [emptyPlacement()]);
  const [newCategory, setNewCategory] = useState<string | null>(null);
  const [newCategoryParent, setNewCategoryParent] = useState("");
  const parentChoices = categoryParentChoices(categories);
  const action = useAction();
  const categoryAction = useAction();
  const unitLocked = (item?.placement_count ?? 0) > 0;

  useEffect(() => {
    if (!unitId && defaultUnit) setUnitId(String(defaultUnit.id));
  }, [defaultUnit, unitId]);

  function updateSpec(index: number, patch: Partial<Specification>) {
    setSpecs(specs.map((spec, i) => (i === index ? { ...spec, ...patch } : spec)));
  }

  function updateLink(index: number, patch: Partial<MarketplaceLink>) {
    setLinks(links.map((link, i) => (i === index ? { ...link, ...patch } : link)));
  }

  function linkError(): string | null {
    if (datasheet.trim() && !isWebUrl(datasheet)) {
      return "Datasheet link must start with http:// or https://";
    }
    for (const [i, link] of links.entries()) {
      if (link.url.trim() && !isWebUrl(link.url)) {
        return `Marketplace link ${i + 1} must start with http:// or https://`;
      }
      if (link.name.trim() && !link.url.trim()) {
        return `Marketplace link ${i + 1} needs a URL`;
      }
    }
    return null;
  }

  function placementError(unit: StockUnit | undefined): string | null {
    for (const [i, row] of placements.entries()) {
      const label = placements.length > 1 ? `Box ${i + 1}` : "Box";
      if (!row.boxId) {
        if (row.quantity.trim() && Number(row.quantity) !== 0) return `Choose a Box for ${label}`;
        continue;
      }
      const problem = unit && quantityError(row.quantity.trim() || "0", unit);
      if (problem) return `${label}: ${problem}`;
    }
    return null;
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    const unit = units.find((u) => String(u.id) === unitId);
    const error = linkError() ?? (item ? null : placementError(unit));
    if (error) {
      action.setError(error);
      return;
    }
    const payload: ItemInput = {
      name: name.trim(),
      manufacturer_part_number: mpn.trim() || null,
      description: description.trim() || null,
      datasheet_url: datasheet.trim() || null,
      marketplace_links: links
        .filter((link) => link.url.trim())
        .map((link) => ({
          name: link.name.trim() || linkHost(link.url),
          url: link.url.trim(),
        })),
      category_id: categoryId ? Number(categoryId) : null,
      stock_unit_id: Number(unitId),
      aliases: aliases
        .split(/[\n,]/)
        .map((alias) => alias.trim())
        .filter(Boolean),
      specifications: specs
        .map((spec) => ({ name: spec.name.trim(), value: spec.value.trim() }))
        .filter((spec) => spec.name && spec.value),
    };
    const create: ItemCreateInput = {
      ...payload,
      placements: placements
        .filter((row) => row.boxId)
        .map((row) => ({
          box_id: Number(row.boxId),
          compartment_id: row.compartmentId ? Number(row.compartmentId) : null,
          quantity: row.quantity.trim() || "0",
        })),
    };
    void action.run(async () => {
      const saved = item
        ? await api.put<Item>(`/items/${item.id}`, payload)
        : await api.post<Item>("/items", create);
      navigate(`/items/${saved.id}`, { replace: true });
    });
  }

  /** Replace the fields with a draft read from a product page (new Items only). */
  function applyDraft({ draft }: ProductDraft) {
    setName(draft.name);
    setMpn(draft.manufacturer_part_number ?? "");
    setDescription(draft.description ?? "");
    // Without AI there is no choice; keep what the user picked.
    if (draft.category_id !== null) setCategoryId(String(draft.category_id));
    if (draft.stock_unit_id !== null) setUnitId(String(draft.stock_unit_id));
    setAliases(draft.aliases.join("\n"));
    if (draft.specifications.length) setSpecs(draft.specifications);
    if (draft.datasheet_url) setDatasheet(draft.datasheet_url);
    setLinks(mergeLinks(links, draft.marketplace_links));
    setNewCategory(null);
    action.setError(undefined);
  }

  function addCategory() {
    void categoryAction.run(async () => {
      const created = await api.post<Category>("/categories", {
        name: (newCategory ?? "").trim(),
        parent_id: newCategoryParent ? Number(newCategoryParent) : null,
      });
      setNewCategory(null);
      setCategoryId(String(created.id));
      onCategoryAdded();
    });
  }

  function cancelNewCategory() {
    setNewCategory(null);
    categoryAction.setError(undefined);
  }

  return (
    <form className="stack" onSubmit={submit}>
      <h1>{item ? `Edit ${item.name}` : "New Item"}</h1>

      {!item && <ProductFill onFill={applyDraft} />}

      <section className="card form">
        <label>
          Name
          <input
            required
            value={name}
            onChange={(event) => setName(event.target.value)}
            placeholder="10 kΩ resistor 0805"
          />
        </label>
        <label>
          Description <span className="muted">(optional)</span>
          <textarea
            rows={3}
            maxLength={2000}
            value={description}
            onChange={(event) => setDescription(event.target.value)}
            placeholder="What it is for, notes on use or sourcing"
          />
        </label>
        {newCategory === null ? (
          <label>
            Category
            <select
              value={categoryId}
              onChange={(event) => {
                if (event.target.value === NEW_CATEGORY) {
                  // Suggest the selected category as the parent when it has room.
                  const roomy = parentChoices.some((c) => String(c.id) === categoryId);
                  setNewCategoryParent(roomy ? categoryId : "");
                  setNewCategory("");
                } else setCategoryId(event.target.value);
              }}
            >
              <option value="">Uncategorised</option>
              {categories.map((category) => (
                <option key={category.id} value={category.id}>
                  {categoryLabel(category)}
                </option>
              ))}
              <option value={NEW_CATEGORY}>+ New category…</option>
            </select>
          </label>
        ) : (
          <div className="field">
            <label htmlFor="new-category">New category</label>
            <div className="inline-form">
              <select
                aria-label="Parent of the new category"
                value={newCategoryParent}
                onChange={(event) => setNewCategoryParent(event.target.value)}
              >
                <option value="">Top level</option>
                {parentChoices.map((choice) => (
                  <option key={choice.id} value={choice.id}>
                    Inside {categoryLabel(choice)}
                  </option>
                ))}
              </select>
              <input
                id="new-category"
                value={newCategory}
                placeholder="Category name, e.g. Resistors"
                autoFocus
                onChange={(event) => setNewCategory(event.target.value)}
                onKeyDown={(event) => {
                  // Enter adds the category instead of submitting the Item form.
                  if (event.key === "Enter") {
                    event.preventDefault();
                    if (newCategory.trim()) addCategory();
                  }
                  if (event.key === "Escape") cancelNewCategory();
                }}
              />
              <button
                type="button"
                disabled={!newCategory.trim() || categoryAction.pending}
                onClick={addCategory}
              >
                Add
              </button>
              <button type="button" className="secondary" onClick={cancelNewCategory}>
                Cancel
              </button>
            </div>
            {categoryAction.error && (
              <p className="notice notice--error" role="alert">
                {categoryAction.error}
              </p>
            )}
          </div>
        )}
        <label>
          Stock unit
          <select
            required
            value={unitId}
            disabled={unitLocked}
            onChange={(event) => setUnitId(event.target.value)}
          >
            {units.map((unit) => (
              <option key={unit.id} value={unit.id}>
                {unit.name} ({unit.code}){unit.continuous ? " — decimal" : ""}
              </option>
            ))}
          </select>
          {unitLocked && (
            <span className="muted small">Fixed once the Item has been placed in a Box.</span>
          )}
        </label>
        <NewUnit
          onAdded={(unit) => {
            setUnitId(String(unit.id));
            onUnitAdded();
          }}
        />
        <label>
          Manufacturer part number <span className="muted">(optional)</span>
          <input
            value={mpn}
            onChange={(event) => setMpn(event.target.value)}
            autoCapitalize="characters"
            spellCheck={false}
          />
        </label>
      </section>

      <section className="card form">
        <h2>Specifications</h2>
        <p className="muted small">
          Fields that tell similar Items apart. A <strong>Package</strong> specification makes
          searches such as <code>10k 0805</code> exclude other packages.
        </p>
        {specs.map((spec, index) => (
          <div className="spec-row" key={index}>
            <input
              aria-label="Specification name"
              placeholder="Name"
              value={spec.name}
              onChange={(event) => updateSpec(index, { name: event.target.value })}
            />
            <input
              aria-label={`${spec.name || "Specification"} value`}
              placeholder="Value"
              value={spec.value}
              onChange={(event) => updateSpec(index, { value: event.target.value })}
            />
            <button
              type="button"
              className="link"
              aria-label={`Remove ${spec.name || "specification"}`}
              onClick={() => setSpecs(specs.filter((_, i) => i !== index))}
            >
              Remove
            </button>
          </div>
        ))}
        <div>
          <button
            type="button"
            className="secondary"
            onClick={() => setSpecs([...specs, { name: "", value: "" }])}
          >
            Add specification
          </button>
        </div>
      </section>

      <section className="card form">
        <h2>Links</h2>
        <label>
          Datasheet <span className="muted">(optional)</span>
          <input
            type="url"
            inputMode="url"
            value={datasheet}
            onChange={(event) => setDatasheet(event.target.value)}
            placeholder="https://…/datasheet.pdf"
            spellCheck={false}
          />
        </label>
        <p className="muted small">
          Up to {MAX_MARKETPLACE_LINKS} shops where this Item can be bought. A blank name uses the
          site&apos;s address.
        </p>
        {links.map((link, index) => (
          <div className="spec-row" key={index}>
            <input
              aria-label={`Marketplace ${index + 1} name`}
              placeholder={linkHost(link.url) || "Shop, e.g. LCSC"}
              value={link.name}
              onChange={(event) => updateLink(index, { name: event.target.value })}
            />
            <input
              type="url"
              inputMode="url"
              aria-label={`Marketplace ${index + 1} URL`}
              placeholder="https://…"
              value={link.url}
              onChange={(event) => updateLink(index, { url: event.target.value })}
              spellCheck={false}
            />
            <button
              type="button"
              className="link"
              aria-label={`Clear marketplace ${index + 1}`}
              disabled={!link.name && !link.url}
              onClick={() => updateLink(index, { name: "", url: "" })}
            >
              Clear
            </button>
          </div>
        ))}
      </section>

      {!item && (
        <PlacementRows
          rows={placements}
          unit={units.find((u) => String(u.id) === unitId)}
          onChange={setPlacements}
        />
      )}

      <section className="card form">
        <label>
          Aliases <span className="muted">(one per line)</span>
          <textarea
            rows={3}
            value={aliases}
            onChange={(event) => setAliases(event.target.value)}
            placeholder={"10k 0805\npull-up resistor"}
          />
        </label>
      </section>

      {action.error && (
        <p className="notice notice--error" role="alert">
          {action.error}
        </p>
      )}
      <div className="actions">
        <button type="submit" disabled={action.pending || !unitId}>
          {item ? "Save changes" : "Create Item"}
        </button>
        <button
          type="button"
          className="secondary"
          onClick={() => navigate(item ? `/items/${item.id}` : "/items")}
        >
          Cancel
        </button>
      </div>
    </form>
  );
}

function NewUnit({ onAdded }: { onAdded: (unit: StockUnit) => void }) {
  const [open, setOpen] = useState(false);
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [continuous, setContinuous] = useState(false);
  const action = useAction();

  if (!open)
    return (
      <div>
        <button type="button" className="link" onClick={() => setOpen(true)}>
          Add a stock unit
        </button>
      </div>
    );

  return (
    <fieldset className="subform">
      <legend>New stock unit</legend>
      <div className="inline-form">
        <input
          aria-label="Unit code"
          placeholder="Code, e.g. g"
          value={code}
          onChange={(event) => setCode(event.target.value)}
        />
        <input
          aria-label="Unit name"
          placeholder="Name, e.g. Grams"
          value={name}
          onChange={(event) => setName(event.target.value)}
        />
      </div>
      <label className="checkbox">
        <input
          type="checkbox"
          checked={continuous}
          onChange={(event) => setContinuous(event.target.checked)}
        />
        Measured in decimals (metres, grams) rather than counted
      </label>
      {action.error && <p className="notice notice--error">{action.error}</p>}
      <div className="actions">
        <button
          type="button"
          className="secondary"
          disabled={!code.trim() || !name.trim() || action.pending}
          onClick={() =>
            void action.run(async () => {
              onAdded(
                await api.post<StockUnit>("/stock-units", {
                  code: code.trim(),
                  name: name.trim(),
                  continuous,
                }),
              );
              setOpen(false);
            })
          }
        >
          Add unit
        </button>
        <button type="button" className="link" onClick={() => setOpen(false)}>
          Cancel
        </button>
      </div>
    </fieldset>
  );
}

/**
 * The Boxes a new Item goes into, each with its own quantity: one kind of part
 * is often split over two or three Boxes. Saved together with the Item.
 */
function PlacementRows({
  rows,
  unit,
  onChange,
}: {
  rows: PlacementDraft[];
  unit: StockUnit | undefined;
  onChange: (rows: PlacementDraft[]) => void;
}) {
  const tree = useApi<RoomTree[]>("/locations");
  const boxes = boxesFromTree(tree.data);

  function update(key: number, patch: Partial<PlacementDraft>) {
    onChange(rows.map((row) => (row.key === key ? { ...row, ...patch } : row)));
  }

  /** Locations ("box:compartment") chosen in the other rows. */
  function takenBy(others: PlacementDraft[]) {
    return new Set(others.filter((r) => r.boxId).map((r) => `${r.boxId}:${r.compartmentId}`));
  }

  return (
    <section className="card form">
      <h2>Boxes</h2>
      <p className="muted small">
        Where this Item is stored. Add a row for each Box when it is split over several, each with
        its own quantity. You can also add Boxes later on the Item page.
      </p>
      <Status loading={tree.loading} error={tree.error}>
        {boxes.length === 0 ? (
          <p className="muted">
            No Boxes yet. Create one under <Link to="/locations">Locations</Link>.
          </p>
        ) : (
          <>
            {rows.map((row, index) => {
              const taken = takenBy(rows.filter((r) => r.key !== row.key));
              const box = boxes.find((b) => String(b.id) === row.boxId);
              const slots = ["", ...(box?.compartments.map((c) => String(c.id)) ?? [])];
              const n = rows.length > 1 ? ` ${index + 1}` : "";
              return (
                <div className="placement-row" key={row.key}>
                  <select
                    aria-label={`Box${n}`}
                    value={row.boxId}
                    onChange={(event) => {
                      const id = event.target.value;
                      const next = boxes.find((b) => String(b.id) === id);
                      const free = ["", ...(next?.compartments.map((c) => String(c.id)) ?? [])];
                      update(row.key, {
                        boxId: id,
                        compartmentId: free.find((c) => !taken.has(`${id}:${c}`)) ?? "",
                      });
                    }}
                  >
                    <option value="">Select a Box…</option>
                    <BoxOptions
                      tree={tree.data}
                      isTaken={(b) =>
                        [b.compartments.map((c) => String(c.id)), ""]
                          .flat()
                          .every((c) => taken.has(`${b.id}:${c}`))
                      }
                    />
                  </select>
                  {box && box.compartments.length > 0 ? (
                    <select
                      aria-label={`Compartment${n}`}
                      value={row.compartmentId}
                      onChange={(event) => update(row.key, { compartmentId: event.target.value })}
                    >
                      {slots.map((slot) => {
                        const name = box.compartments.find((c) => String(c.id) === slot)?.name;
                        const used = taken.has(`${box.id}:${slot}`);
                        return (
                          <option key={slot} value={slot} disabled={used}>
                            {name ?? "Whole Box"}
                            {used ? " (already listed)" : ""}
                          </option>
                        );
                      })}
                    </select>
                  ) : (
                    <span className="muted small placement-row__whole">
                      {box ? "Whole Box" : ""}
                    </span>
                  )}
                  <input
                    type="number"
                    min="0"
                    aria-label={`Quantity${n}${unit ? ` in ${unit.name.toLowerCase()}` : ""}`}
                    placeholder={unit ? `0 ${unit.code}` : "0"}
                    value={row.quantity}
                    onChange={(event) => update(row.key, { quantity: event.target.value })}
                    {...(unit ? quantityInputProps(unit) : {})}
                  />
                  <IconButton
                    icon="trash"
                    tone="danger"
                    label={`Remove Box${n} row`}
                    unavailable={rows.length === 1 && !row.boxId && !row.quantity}
                    onClick={() =>
                      onChange(
                        rows.length === 1
                          ? [emptyPlacement()]
                          : rows.filter((r) => r.key !== row.key),
                      )
                    }
                  />
                </div>
              );
            })}
            <div>
              <button
                type="button"
                className="secondary"
                onClick={() => onChange([...rows, emptyPlacement()])}
              >
                + Add another Box
              </button>
            </div>
          </>
        )}
      </Status>
    </section>
  );
}
