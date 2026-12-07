import { type ReactNode, useEffect } from "react";

import { api, type ItemDetail, type StockEntry, useApi } from "../api";
import { AdjustStock, AssignStock, LocationTrail, Status, useAction } from "../components";
import { boxLabel, categoryLabel, formatQuantity, hasStock, linkHost } from "../format";
import { Link, navigate } from "../router";

export function ItemPage({ id }: { id: string }) {
  const item = useApi<ItemDetail>(`/items/${id}`);
  const action = useAction();

  useEffect(() => {
    if (item.data && window.location.hash === "#assign") {
      document.getElementById("assign")?.scrollIntoView();
    }
  }, [item.data]);

  if (!item.data) return <Status loading={item.loading} error={item.error} />;
  const data = item.data;
  const unit = data.stock_unit;

  function replacePlacement(updated: StockEntry) {
    const placements = data.placements.map((p) => (p.id === updated.id ? updated : p));
    item.setData({ ...data, placements });
    item.reload(); // the API sums the exact decimal total
  }

  return (
    <article className="stack">
      <header className="page-head">
        <div>
          <p className="eyebrow">
            {data.category ? categoryLabel(data.category) : "Uncategorised"}
          </p>
          <h1>{data.name}</h1>
          {data.archived && <span className="badge">Archived</span>}
        </div>
        <div className="actions">
          <Link className="button secondary" to={`/items/${data.id}/edit`}>
            Edit
          </Link>
          <button
            type="button"
            className="secondary"
            disabled={action.pending}
            onClick={() =>
              void action.run(async () => {
                await api.post(`/items/${data.id}/${data.archived ? "restore" : "archive"}`);
                item.reload();
              })
            }
          >
            {data.archived ? "Restore" : "Archive"}
          </button>
          {data.placement_count === 0 && (
            <button
              type="button"
              className="danger"
              disabled={action.pending}
              onClick={() => {
                if (!window.confirm(`Delete “${data.name}”? It has no stock history.`)) return;
                void action.run(async () => {
                  await api.delete(`/items/${data.id}`);
                  navigate("/items");
                });
              }}
            >
              Delete
            </button>
          )}
        </div>
      </header>
      {action.error && <p className="notice notice--error">{action.error}</p>}

      <section className="card stack">
        {data.description && <p className="item-description">{data.description}</p>}
        <dl className="facts">
          <dt>Total</dt>
          <dd className={hasStock(data.total_quantity) ? "" : "muted"}>
            {formatQuantity(data.total_quantity, unit)}
          </dd>
          <dt>Stock unit</dt>
          <dd>
            {unit.name} {unit.continuous ? "(decimal)" : "(whole numbers)"}
          </dd>
          {data.manufacturer_part_number && (
            <>
              <dt>Part number</dt>
              <dd>
                <code>{data.manufacturer_part_number}</code>
              </dd>
            </>
          )}
          {data.specifications.map((spec) => (
            <Fact key={spec.name} term={spec.name} value={spec.value} />
          ))}
          {data.aliases.length > 0 && <Fact term="Aliases" value={data.aliases.join(", ")} />}
          {data.datasheet_url && (
            <>
              <dt>Datasheet</dt>
              <dd>
                <ExternalLink href={data.datasheet_url}>
                  {linkHost(data.datasheet_url)}
                </ExternalLink>
              </dd>
            </>
          )}
          {data.marketplace_links.length > 0 && (
            <>
              <dt>Buy from</dt>
              <dd className="link-list">
                {data.marketplace_links.map((link) => (
                  <ExternalLink key={link.url} href={link.url}>
                    {link.name}
                  </ExternalLink>
                ))}
              </dd>
            </>
          )}
        </dl>
      </section>

      <section className="stack">
        <h2>Placements</h2>
        {data.placements.length === 0 && <p className="muted">Not placed in any Box yet.</p>}
        <ul className="placements">
          {data.placements.map((entry) => (
            <li
              key={entry.id}
              className={
                hasStock(entry.quantity) ? "card placement" : "card placement placement--empty"
              }
            >
              <div className="placement__head">
                <Link to={`/boxes/${encodeURIComponent(entry.box.code)}?entry=${entry.id}`}>
                  <strong>{boxLabel(entry.box, entry.compartment)}</strong>
                </Link>
                <span className="placement__qty">{formatQuantity(entry.quantity, unit)}</span>
              </div>
              <p className="muted small">
                <LocationTrail box={entry.box} />
                {entry.box.description && ` · ${entry.box.description}`}
              </p>
              <AdjustStock entry={entry} unit={unit} onChange={replacePlacement} />
            </li>
          ))}
        </ul>
      </section>

      <section className="card stack" id="assign">
        <h2>Assign stock to a Box</h2>
        <AssignStock item={data} onAssigned={item.reload} />
      </section>
    </article>
  );
}

function Fact({ term, value }: { term: string; value: string }) {
  return (
    <>
      <dt>{term}</dt>
      <dd>{value}</dd>
    </>
  );
}

function ExternalLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <a href={href} target="_blank" rel="noopener noreferrer">
      {children}
    </a>
  );
}
