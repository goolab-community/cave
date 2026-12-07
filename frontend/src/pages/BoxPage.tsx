import { type FormEvent, useEffect, useState } from "react";

import {
  api,
  type BoxDetail,
  type Compartment,
  type RoomTree,
  type StockEntry,
  useApi,
} from "../api";
import {
  AddByName,
  AdjustStock,
  IconButton,
  ItemThumb,
  LocationTrail,
  Status,
  useAction,
} from "../components";
import { formatQuantity, hasStock, specSummary } from "../format";
import { Link, useLocation } from "../router";

export function BoxPage({ code }: { code: string }) {
  const box = useApi<BoxDetail>(`/boxes/${encodeURIComponent(code)}`);
  const { params } = useLocation();
  const focused = Number(params.get("entry")) || null;
  const [editing, setEditing] = useState(false);
  const action = useAction();

  useEffect(() => {
    if (box.data && focused) {
      document.getElementById(`entry-${focused}`)?.scrollIntoView({ block: "center" });
    }
  }, [box.data, focused]);

  if (!box.data) return <Status loading={box.loading} error={box.error} />;
  const data = box.data;

  const removed = data.removed_at !== null;
  const holdsStock = data.contents.some((entry) => hasStock(entry.quantity));
  const boxPath = `/boxes/${encodeURIComponent(data.code)}`;

  function remove() {
    if (
      !window.confirm(
        `Remove Box ${data.code}? It disappears from locations and search; ` +
          `its ID stays reserved and it can be restored.`,
      )
    )
      return;
    void action.run(async () => {
      await api.post(`${boxPath}/remove`);
      box.reload();
    });
  }

  function restore() {
    void action.run(async () => {
      await api.post(`${boxPath}/restore`);
      box.reload();
    });
  }

  function replaceEntry(updated: StockEntry) {
    box.setData({
      ...data,
      contents: data.contents.map((e) => (e.id === updated.id ? updated : e)),
    });
  }

  return (
    <article className="stack">
      <header className="page-head">
        <div>
          <p className="eyebrow">
            <LocationTrail box={data} />
          </p>
          <h1>
            <span className="box-code">{data.code}</span> {data.description}
          </h1>
          {data.mixed && <span className="badge">Mixed Box</span>}
          {removed && <span className="badge badge--danger">Removed</span>}
        </div>
        {removed ? (
          <div className="actions">
            <button type="button" disabled={action.pending} onClick={restore}>
              Restore
            </button>
          </div>
        ) : (
          !editing && (
            <div className="actions">
              <button type="button" className="secondary" onClick={() => setEditing(true)}>
                Edit or move
              </button>
              <button
                type="button"
                className="danger"
                aria-disabled={holdsStock || undefined}
                data-tooltip={
                  holdsStock ? "Use or move all stock out of this Box first" : undefined
                }
                disabled={action.pending}
                onClick={holdsStock ? undefined : remove}
              >
                Remove
              </button>
            </div>
          )
        )}
      </header>

      {removed && (
        <p className="notice">
          This Box was removed on {new Date(data.removed_at!).toLocaleDateString()}. Its ID{" "}
          <strong>{data.code}</strong> stays reserved, so its label never points to another Box.
          Restore it to use it again.
        </p>
      )}
      {action.error && (
        <p className="notice notice--error" role="alert">
          {action.error}
        </p>
      )}

      {editing && (
        <EditBox
          box={data}
          onDone={(updated) => {
            setEditing(false);
            if (updated) box.reload();
          }}
        />
      )}

      <section className="stack">
        <h2>Contents</h2>
        {data.contents.length === 0 &&
          (removed ? (
            <p className="muted">Empty.</p>
          ) : (
            <p className="muted">
              Empty. Open an Item from <Link to="/items">the catalogue</Link> and assign it here.
            </p>
          ))}
        <ul className="placements">
          {data.contents.map((entry) => {
            const classes = ["card", "placement"];
            if (!hasStock(entry.quantity)) classes.push("placement--empty");
            if (entry.id === focused) classes.push("placement--focused");
            return (
              <li key={entry.id} id={`entry-${entry.id}`} className={classes.join(" ")}>
                <div className="placement__head">
                  <ItemThumb url={entry.item.image_url} size={48} />
                  <Link className="placement__name" to={`/items/${entry.item.id}`}>
                    <strong>{entry.item.name}</strong>
                  </Link>
                  <span className="placement__qty">
                    {formatQuantity(entry.quantity, entry.item.stock_unit)}
                  </span>
                </div>
                <p className="muted small">
                  {entry.compartment ? `Compartment ${entry.compartment.name}` : "Loose in Box"}
                  {entry.item.specifications.length > 0 &&
                    ` · ${specSummary(entry.item.specifications)}`}
                  {entry.item.archived && " · archived Item"}
                </p>
                {!removed && (
                  <AdjustStock entry={entry} unit={entry.item.stock_unit} onChange={replaceEntry} />
                )}
              </li>
            );
          })}
        </ul>
      </section>

      {!removed && (
        <section className="card stack">
          <h2>Compartments</h2>
          {data.compartments.length === 0 ? (
            <p className="muted small">None. Add compartments if the Box is subdivided.</p>
          ) : (
            <ul className="compartments">
              {data.compartments.map((compartment) => (
                <CompartmentRow
                  key={compartment.id}
                  boxCode={data.code}
                  compartment={compartment}
                  inUse={data.contents.some((e) => e.compartment?.id === compartment.id)}
                  onChange={box.reload}
                />
              ))}
            </ul>
          )}
          <AddByName
            label="New compartment"
            placeholder="Compartment, e.g. C4"
            onAdd={async (name) => {
              await api.post(`/boxes/${encodeURIComponent(data.code)}/compartments`, { name });
              box.reload();
            }}
          />
        </section>
      )}
    </article>
  );
}

function CompartmentRow({
  boxCode,
  compartment,
  inUse,
  onChange,
}: {
  boxCode: string;
  compartment: Compartment;
  inUse: boolean;
  onChange: () => void;
}) {
  const path = `/boxes/${encodeURIComponent(boxCode)}/compartments/${compartment.id}`;
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(compartment.name);
  const action = useAction();

  function rename(event: FormEvent) {
    event.preventDefault();
    void action.run(async () => {
      await api.patch(path, { name: draft.trim() });
      setEditing(false);
      onChange();
    });
  }

  function remove() {
    if (!window.confirm(`Remove compartment ${compartment.name} from ${boxCode}?`)) return;
    void action.run(async () => {
      await api.delete(path);
      onChange();
    });
  }

  return (
    <li className="compartment">
      {editing ? (
        <form className="inline-form compartment__edit" onSubmit={rename}>
          <input
            aria-label={`New name for compartment ${compartment.name}`}
            value={draft}
            required
            autoFocus
            onChange={(event) => setDraft(event.target.value)}
          />
          <div className="actions">
            <button type="submit" disabled={action.pending || !draft.trim()}>
              Save
            </button>
            <button
              type="button"
              className="secondary"
              onClick={() => {
                setEditing(false);
                action.setError(undefined);
              }}
            >
              Cancel
            </button>
          </div>
        </form>
      ) : (
        <>
          <span className="compartment__name">{compartment.name}</span>
          <div className="actions">
            <IconButton
              icon="edit"
              label={`Rename ${compartment.name}`}
              onClick={() => {
                setDraft(compartment.name);
                setEditing(true);
              }}
            />
            <IconButton
              icon="trash"
              tone="danger"
              label={
                inUse
                  ? `${compartment.name} holds stock and cannot be removed`
                  : `Remove ${compartment.name}`
              }
              unavailable={inUse}
              disabled={action.pending}
              onClick={remove}
            />
          </div>
        </>
      )}
      {action.error && (
        <p className="notice notice--error compartment__error" role="alert">
          {action.error}
        </p>
      )}
    </li>
  );
}

function EditBox({ box, onDone }: { box: BoxDetail; onDone: (updated: boolean) => void }) {
  const tree = useApi<RoomTree[]>("/locations");
  const [description, setDescription] = useState(box.description);
  const [mixed, setMixed] = useState(box.mixed);
  const [shelfId, setShelfId] = useState(String(box.location.shelf.id));
  const action = useAction();

  function submit(event: FormEvent) {
    event.preventDefault();
    void action.run(async () => {
      await api.patch(`/boxes/${encodeURIComponent(box.code)}`, {
        description: description.trim(),
        mixed,
        shelf_id: Number(shelfId),
      });
      onDone(true);
    });
  }

  return (
    <form className="card form" onSubmit={submit}>
      <p className="muted small">
        The Box ID <strong>{box.code}</strong> is permanent and stays the same when the Box moves.
      </p>
      <label>
        Description
        <input value={description} onChange={(event) => setDescription(event.target.value)} />
      </label>
      <label>
        Shelf
        <select value={shelfId} onChange={(event) => setShelfId(event.target.value)}>
          {tree.data?.map((room) =>
            room.racks.flatMap((rack) =>
              rack.shelves.map((shelf) => (
                <option key={shelf.id} value={shelf.id}>
                  {room.name} › {rack.name} › {shelf.name}
                </option>
              )),
            ),
          )}
        </select>
      </label>
      <label className="checkbox">
        <input
          type="checkbox"
          checked={mixed}
          onChange={(event) => setMixed(event.target.checked)}
        />
        Mixed Box
      </label>
      {(action.error ?? tree.error) && (
        <p className="notice notice--error">{action.error ?? tree.error}</p>
      )}
      <div className="actions">
        <button type="submit" disabled={action.pending || !tree.data}>
          Save
        </button>
        <button type="button" className="secondary" onClick={() => onDone(false)}>
          Cancel
        </button>
      </div>
    </form>
  );
}
