import { type DragEvent, type ReactNode, useEffect, useRef, useState } from "react";

import { api, fetchImage, type Item, type ItemDetail, type StockEntry, useApi } from "../api";
import {
  AdjustStock,
  AssignStock,
  ItemThumb,
  LocationTrail,
  Status,
  useAction,
} from "../components";
import { boxLabel, categoryLabel, formatQuantity, hasStock, linkHost } from "../format";
import { droppedImage, shrinkImage } from "../image";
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
        <ItemImage
          item={data}
          onChange={(updated) => item.setData({ ...data, image_url: updated.image_url })}
        />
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

/** Drags that may carry a picture: files, or an image or link from a web page. */
const DROP_TYPES = ["Files", "text/uri-list", "text/html"];

/**
 * The Item's picture with Add, Replace, and Remove. A picture can also be dropped
 * on it: a file, or an image dragged from another browser tab. Every picture is
 * shrunk in the browser before upload.
 */
function ItemImage({ item, onChange }: { item: Item; onChange: (updated: Item) => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [confirming, setConfirming] = useState(false);
  const [dragging, setDragging] = useState(false);
  const action = useAction();
  const path = `/items/${item.id}/image`;

  function upload(image: Blob | Promise<Blob>) {
    void action.run(async () => {
      onChange(await api.put<Item>(path, await shrinkImage(await image)));
    });
  }

  function acceptsDrag(event: DragEvent) {
    return !action.pending && event.dataTransfer.types.some((t) => DROP_TYPES.includes(t));
  }

  function dragOver(event: DragEvent) {
    if (!acceptsDrag(event)) return;
    event.preventDefault(); // allow the drop
    event.dataTransfer.dropEffect = "copy";
    setDragging(true);
  }

  function dragLeave(event: DragEvent<HTMLElement>) {
    // Moving onto a child also fires dragleave; only leaving the area counts.
    if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setDragging(false);
  }

  function drop(event: DragEvent) {
    if (!acceptsDrag(event)) return;
    event.preventDefault(); // keep the browser from opening the dropped picture
    setDragging(false);
    // The drop's data is readable only now, before any await.
    const dropped = droppedImage(event.dataTransfer);
    if (!dropped) {
      action.setError("Drop a picture: an image file, or an image from a web page.");
      return;
    }
    setConfirming(false);
    upload("file" in dropped ? dropped.file : fetchImage(dropped.url));
  }

  return (
    <div
      className={dragging ? "item-image item-image--drop" : "item-image"}
      onDragEnter={dragOver}
      onDragOver={dragOver}
      onDragLeave={dragLeave}
      onDrop={drop}
    >
      <ItemThumb url={item.image_url} size={160} alt={`Picture of ${item.name}`} />
      <div className="stack">
        <input
          ref={input}
          type="file"
          accept="image/*"
          hidden
          onChange={(event) => {
            const file = event.target.files?.[0];
            if (file) upload(file);
            event.target.value = ""; // choosing the same file again still uploads
          }}
        />
        {confirming ? (
          <div
            className="notice notice--warning stack"
            role="alertdialog"
            aria-label="Remove picture"
          >
            <p>Remove the picture of {item.name}?</p>
            <div className="actions">
              <button
                type="button"
                className="danger"
                disabled={action.pending}
                onClick={() =>
                  void action.run(async () => {
                    onChange(await api.delete<Item>(path));
                    setConfirming(false);
                  })
                }
              >
                Remove
              </button>
              <button type="button" className="secondary" onClick={() => setConfirming(false)}>
                Cancel
              </button>
            </div>
          </div>
        ) : (
          <div className="actions">
            <button
              type="button"
              className="secondary"
              disabled={action.pending}
              onClick={() => input.current?.click()}
            >
              {action.pending ? "Uploading…" : item.image_url ? "Replace picture" : "Add picture"}
            </button>
            {item.image_url && (
              <button
                type="button"
                className="danger"
                disabled={action.pending}
                onClick={() => setConfirming(true)}
              >
                Remove picture
              </button>
            )}
          </div>
        )}
        {dragging && <p className="muted small drop-hint">Drop to use this picture</p>}
        {action.error && <p className="notice notice--error">{action.error}</p>}
      </div>
    </div>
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
