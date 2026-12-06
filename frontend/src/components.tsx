import { type FormEvent, type ReactNode, useState } from "react";

import {
  api,
  type Box,
  type ItemDetail,
  type RoomTree,
  type StockEntry,
  type StockUnit,
  useApi,
} from "./api";
import { formatQuantity, quantityError, quantityInputProps } from "./format";
import { Link } from "./router";

export function Status({
  loading,
  error,
  children,
}: {
  loading?: boolean;
  error?: string;
  children?: ReactNode;
}) {
  if (error)
    return (
      <p className="notice notice--error" role="alert">
        {error}
      </p>
    );
  if (loading) return <p className="muted">Loading…</p>;
  return <>{children}</>;
}

function message(reason: unknown) {
  return reason instanceof Error ? reason.message : String(reason);
}

/** Runs an async action, tracking pending state and the last error. */
export function useAction() {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string>();
  async function run(action: () => Promise<void>) {
    setPending(true);
    setError(undefined);
    try {
      await action();
    } catch (reason) {
      setError(message(reason));
    } finally {
      setPending(false);
    }
  }
  return { pending, error, run, setError };
}

/** Receive or use stock in one placement. */
export function AdjustStock({
  entry,
  unit,
  onChange,
}: {
  entry: Pick<StockEntry, "id" | "quantity">;
  unit: StockUnit;
  onChange: (entry: StockEntry) => void;
}) {
  const [amount, setAmount] = useState("");
  const action = useAction();

  function submit(direction: 1 | -1) {
    const problem = quantityError(amount, unit, { allowZero: false });
    if (problem) {
      action.setError(problem);
      return;
    }
    if (direction < 0 && Number(amount) > Number(entry.quantity)) {
      action.setError(`Only ${formatQuantity(entry.quantity, unit)} available here`);
      return;
    }
    void action.run(async () => {
      const signed = direction < 0 ? `-${amount.trim()}` : amount.trim();
      onChange(
        await api.post<StockEntry>(`/stock-entries/${entry.id}/adjustments`, {
          amount: signed,
          note: direction < 0 ? "Used" : "Received",
        }),
      );
      setAmount("");
    });
  }

  return (
    <form
      className="adjust"
      onSubmit={(event) => {
        event.preventDefault();
        submit(-1);
      }}
    >
      <label className="visually-hidden" htmlFor={`adjust-${entry.id}`}>
        Amount in {unit.name.toLowerCase()}
      </label>
      <input
        id={`adjust-${entry.id}`}
        type="number"
        min="0"
        placeholder={unit.code}
        value={amount}
        onChange={(event) => setAmount(event.target.value)}
        {...quantityInputProps(unit)}
      />
      <button type="submit" disabled={action.pending || !amount}>
        Use
      </button>
      <button
        type="button"
        className="secondary"
        disabled={action.pending || !amount}
        onClick={() => submit(1)}
      >
        Receive
      </button>
      {action.error && (
        <p className="notice notice--error adjust__error" role="alert">
          {action.error}
        </p>
      )}
    </form>
  );
}

export function boxesFromTree(tree: RoomTree[] | undefined) {
  const boxes: Box[] = [];
  tree?.forEach((room) =>
    room.racks.forEach((rack) => rack.shelves.forEach((shelf) => boxes.push(...shelf.boxes))),
  );
  return boxes;
}

/** Place an Item in an existing Box (and optional Compartment). */
export function AssignStock({ item, onAssigned }: { item: ItemDetail; onAssigned: () => void }) {
  const tree = useApi<RoomTree[]>("/locations");
  const [boxId, setBoxId] = useState("");
  const [compartmentId, setCompartmentId] = useState("");
  const [quantity, setQuantity] = useState("0");
  const action = useAction();

  const boxes = boxesFromTree(tree.data);
  const box = boxes.find((b) => String(b.id) === boxId);
  const taken = new Set(
    item.placements
      .filter((p) => p.box.id === box?.id)
      .map((p) => (p.compartment ? String(p.compartment.id) : "")),
  );

  function submit(event: FormEvent) {
    event.preventDefault();
    const problem = quantityError(quantity, item.stock_unit);
    if (problem) {
      action.setError(problem);
      return;
    }
    void action.run(async () => {
      await api.post("/stock-entries", {
        item_id: item.id,
        box_id: Number(boxId),
        compartment_id: compartmentId ? Number(compartmentId) : null,
        quantity: quantity.trim(),
      });
      setBoxId("");
      setCompartmentId("");
      setQuantity("0");
      onAssigned();
    });
  }

  if (item.archived) return <p className="muted">Restore this Item to assign stock.</p>;

  return (
    <Status loading={tree.loading} error={tree.error}>
      {boxes.length === 0 ? (
        <p className="muted">
          No Boxes yet. Create one under <Link to="/locations">Locations</Link>.
        </p>
      ) : (
        <form className="form" onSubmit={submit}>
          <label>
            Box
            <select
              required
              value={boxId}
              onChange={(event) => {
                setBoxId(event.target.value);
                setCompartmentId("");
              }}
            >
              <option value="">Select a Box…</option>
              {tree.data?.map((room) =>
                room.racks.flatMap((rack) =>
                  rack.shelves.map((shelf) => (
                    <optgroup key={shelf.id} label={`${room.name} › ${rack.name} › ${shelf.name}`}>
                      {shelf.boxes.map((b) => (
                        <option key={b.id} value={b.id}>
                          {b.code}
                          {b.description ? ` — ${b.description}` : ""}
                        </option>
                      ))}
                    </optgroup>
                  )),
                ),
              )}
            </select>
          </label>
          {box && box.compartments.length > 0 && (
            <label>
              Compartment
              <select
                value={compartmentId}
                onChange={(event) => setCompartmentId(event.target.value)}
              >
                <option value="" disabled={taken.has("")}>
                  Whole Box{taken.has("") ? " (already placed)" : ""}
                </option>
                {box.compartments.map((c) => (
                  <option key={c.id} value={c.id} disabled={taken.has(String(c.id))}>
                    {c.name}
                    {taken.has(String(c.id)) ? " (already placed)" : ""}
                  </option>
                ))}
              </select>
            </label>
          )}
          <label>
            Initial quantity ({item.stock_unit.name.toLowerCase()})
            <input
              type="number"
              min="0"
              required
              value={quantity}
              onChange={(event) => setQuantity(event.target.value)}
              {...quantityInputProps(item.stock_unit)}
            />
          </label>
          {action.error && (
            <p className="notice notice--error" role="alert">
              {action.error}
            </p>
          )}
          <div className="actions">
            <button type="submit" disabled={action.pending || !boxId}>
              Assign to Box
            </button>
          </div>
        </form>
      )}
    </Status>
  );
}

/** A name that can be renamed in place. */
export function EditableName({
  value,
  label,
  onSave,
}: {
  value: string;
  label: string;
  onSave: (name: string) => Promise<void>;
}) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(value);
  const action = useAction();

  if (!editing)
    return (
      <span className="editable">
        <span>{value}</span>
        <button
          type="button"
          className="link"
          aria-label={`Rename ${label} ${value}`}
          onClick={() => {
            setDraft(value);
            setEditing(true);
          }}
        >
          Rename
        </button>
      </span>
    );

  return (
    <form
      className="inline-form"
      onSubmit={(event) => {
        event.preventDefault();
        void action.run(async () => {
          await onSave(draft.trim());
          setEditing(false);
        });
      }}
    >
      <input
        aria-label={`${label} name`}
        value={draft}
        required
        autoFocus
        onChange={(event) => setDraft(event.target.value)}
      />
      <button type="submit" disabled={action.pending}>
        Save
      </button>
      <button type="button" className="secondary" onClick={() => setEditing(false)}>
        Cancel
      </button>
      {action.error && <span className="notice notice--error">{action.error}</span>}
    </form>
  );
}

/** A one-field form for adding a named record. */
export function AddByName({
  label,
  placeholder,
  onAdd,
}: {
  label: string;
  placeholder?: string;
  onAdd: (name: string) => Promise<void>;
}) {
  const [name, setName] = useState("");
  const action = useAction();
  return (
    <form
      className="inline-form"
      onSubmit={(event) => {
        event.preventDefault();
        void action.run(async () => {
          await onAdd(name.trim());
          setName("");
        });
      }}
    >
      <input
        aria-label={label}
        placeholder={placeholder ?? label}
        value={name}
        required
        onChange={(event) => setName(event.target.value)}
      />
      <button type="submit" className="secondary" disabled={action.pending || !name.trim()}>
        Add
      </button>
      {action.error && <span className="notice notice--error">{action.error}</span>}
    </form>
  );
}

const ICONS = {
  edit: (
    <>
      <path d="M12 20h9" />
      <path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z" />
    </>
  ),
  trash: (
    <>
      <path d="M3 6h18" />
      <path d="M8 6V4h8v2" />
      <path d="M6 6l1 14h10l1-14" />
      <path d="M10 11v6M14 11v6" />
    </>
  ),
};

/**
 * A square button showing only an icon; its label appears as a tooltip on hover
 * and focus and is announced by screen readers. `unavailable` keeps the button
 * hoverable (unlike `disabled`) so the tooltip can explain why it cannot be used.
 */
export function IconButton({
  icon,
  label,
  tone = "default",
  unavailable = false,
  disabled,
  onClick,
}: {
  icon: keyof typeof ICONS;
  label: string;
  tone?: "default" | "danger";
  unavailable?: boolean;
  disabled?: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      className={`icon-button icon-button--${tone}`}
      aria-label={label}
      aria-disabled={unavailable || undefined}
      data-tooltip={label}
      disabled={disabled}
      onClick={unavailable ? undefined : onClick}
    >
      <svg
        viewBox="0 0 24 24"
        width="20"
        height="20"
        fill="none"
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden="true"
      >
        {ICONS[icon]}
      </svg>
    </button>
  );
}
