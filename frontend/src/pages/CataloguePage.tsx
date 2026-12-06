import { useState } from "react";

import { api, type Category, type CategoryUsage, type ItemPage, useApi } from "../api";
import { AddByName, EditableName, IconButton, Status, useAction } from "../components";
import { formatQuantity, hasStock, specSummary } from "../format";
import { Link, navigate, useLocation } from "../router";

const PAGE_SIZE = 25;

export function CataloguePage() {
  const { params } = useLocation();
  const page = Math.max(0, Number(params.get("page") ?? 0) || 0);
  const categoryId = params.get("category") ?? "";
  const archived = params.get("archived") === "1";

  const query = new URLSearchParams({
    limit: String(PAGE_SIZE),
    offset: String(page * PAGE_SIZE),
    include_archived: String(archived),
  });
  if (categoryId) query.set("category_id", categoryId);
  const items = useApi<ItemPage>(`/items?${query}`);
  const categories = useApi<Category[]>("/categories");

  function setFilter(changes: Record<string, string | null>) {
    const next = new URLSearchParams(params);
    next.delete("page");
    Object.entries(changes).forEach(([key, value]) =>
      value ? next.set(key, value) : next.delete(key),
    );
    navigate(`/items${next.size ? `?${next}` : ""}`, { replace: true });
  }

  function goToPage(target: number) {
    const next = new URLSearchParams(params);
    next.set("page", String(target));
    navigate(`/items?${next}`);
  }

  const lastPage = items.data ? Math.max(0, Math.ceil(items.data.total / PAGE_SIZE) - 1) : 0;

  return (
    <div className="stack">
      <header className="page-head">
        <h1>Catalogue</h1>
        <Link className="button" to="/items/new">
          New Item
        </Link>
      </header>

      <div className="filters">
        <label>
          Category
          <select
            value={categoryId}
            onChange={(event) => setFilter({ category: event.target.value || null })}
          >
            <option value="">All categories</option>
            {categories.data?.map((category) => (
              <option key={category.id} value={category.id}>
                {category.name}
              </option>
            ))}
          </select>
        </label>
        <label className="checkbox">
          <input
            type="checkbox"
            checked={archived}
            onChange={(event) => setFilter({ archived: event.target.checked ? "1" : null })}
          />
          Include archived
        </label>
      </div>

      <Status loading={items.loading && !items.data} error={items.error}>
        {items.data?.items.length === 0 && <p className="muted">No Items yet.</p>}
        <ul className="list">
          {items.data?.items.map((item) => (
            <li
              key={item.id}
              className={hasStock(item.total_quantity) ? "list__row" : "list__row muted"}
            >
              <Link to={`/items/${item.id}`} className="list__main">
                <span>
                  {item.name}
                  {item.archived && <span className="badge">Archived</span>}
                </span>
                <span className="small muted">
                  {[item.category?.name, specSummary(item.specifications)]
                    .filter(Boolean)
                    .join(" · ")}
                </span>
              </Link>
              <span className="list__qty">
                {item.placement_count === 0
                  ? "Not placed"
                  : formatQuantity(item.total_quantity, item.stock_unit)}
              </span>
            </li>
          ))}
        </ul>
        {items.data && items.data.total > PAGE_SIZE && (
          <nav className="pager" aria-label="Pages">
            <button
              type="button"
              className="secondary"
              disabled={page === 0}
              onClick={() => goToPage(page - 1)}
            >
              Previous
            </button>
            <span>
              Page {page + 1} of {lastPage + 1}
            </span>
            <button
              type="button"
              className="secondary"
              disabled={page >= lastPage}
              onClick={() => goToPage(page + 1)}
            >
              Next
            </button>
          </nav>
        )}
      </Status>

      <section className="card stack">
        <h2>Categories</h2>
        <Status loading={categories.loading && !categories.data} error={categories.error}>
          <ul className="plain">
            {categories.data?.map((category) => (
              <CategoryRow
                key={category.id}
                category={category}
                onChange={() => {
                  categories.reload();
                  items.reload();
                }}
                onRemoved={() => {
                  if (categoryId === String(category.id)) setFilter({ category: null });
                  categories.reload();
                  items.reload();
                }}
              />
            ))}
          </ul>
          <AddByName
            label="New category"
            onAdd={async (name) => {
              await api.post("/categories", { name });
              categories.reload();
            }}
          />
        </Status>
      </section>
    </div>
  );
}

function CategoryRow({
  category,
  onChange,
  onRemoved,
}: {
  category: Category;
  onChange: () => void;
  onRemoved: () => void;
}) {
  // Set while the removal warning is open.
  const [usage, setUsage] = useState<CategoryUsage | null>(null);
  const action = useAction();
  const path = `/categories/${category.id}`;

  function cancel() {
    setUsage(null);
    action.setError(undefined);
  }

  return (
    <li className="category">
      <div className="category__row">
        <EditableName
          label="category"
          value={category.name}
          onSave={async (name) => {
            await api.patch(path, { name });
            onChange();
          }}
        />
        {!usage && (
          <IconButton
            icon="trash"
            tone="danger"
            label={`Remove category ${category.name}`}
            disabled={action.pending}
            onClick={() =>
              void action.run(async () => setUsage(await api.get<CategoryUsage>(`${path}/usage`)))
            }
          />
        )}
      </div>
      {usage && (
        <div
          className={usage.total ? "notice notice--warning stack" : "notice stack"}
          role="alertdialog"
          aria-label={`Remove category ${category.name}`}
        >
          {usage.total === 0 ? (
            <p>
              Remove <strong>{category.name}</strong>? No Items use it.
            </p>
          ) : (
            <>
              <p>
                <strong>{category.name}</strong> is used by {usage.total}{" "}
                {usage.total === 1 ? "Item" : "Items"}. Removing it makes{" "}
                {usage.total === 1 ? "it" : "them"} <strong>Uncategorised</strong>; no Item is
                deleted.
              </p>
              <ul className="category__items">
                {usage.items.map((item) => (
                  <li key={item.id}>
                    <Link to={`/items/${item.id}`}>{item.name}</Link>
                    {item.archived && <span className="badge">Archived</span>}
                  </li>
                ))}
              </ul>
              {usage.total > usage.items.length && (
                <p>
                  <Link to={`/items?category=${category.id}&archived=1`}>
                    and {usage.total - usage.items.length} more
                  </Link>
                </p>
              )}
            </>
          )}
          {action.error && (
            <p className="notice notice--error" role="alert">
              {action.error}
            </p>
          )}
          <div className="actions">
            <button
              type="button"
              className="danger"
              autoFocus
              disabled={action.pending}
              onClick={() =>
                void action.run(async () => {
                  await api.delete(path);
                  setUsage(null);
                  onRemoved();
                })
              }
            >
              {usage.total ? "Remove anyway" : "Remove"}
            </button>
            <button type="button" className="secondary" onClick={cancel}>
              Cancel
            </button>
          </div>
        </div>
      )}
      {!usage && action.error && (
        <p className="notice notice--error" role="alert">
          {action.error}
        </p>
      )}
    </li>
  );
}
