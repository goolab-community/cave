import { type FormEvent, type ReactNode, useState } from "react";

import {
  api,
  type Box,
  type BoxSummary,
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

/**
 * Every active Box as `<option>`s grouped by Shelf, for a Box `<select>`.
 * `isTaken` disables a Box the Item already fills completely.
 */
export function BoxOptions({
  tree,
  isTaken,
}: {
  tree: RoomTree[] | undefined;
  isTaken?: (box: Box) => boolean;
}) {
  return (
    <>
      {tree?.map((room) =>
        room.racks.flatMap((rack) =>
          rack.shelves.map((shelf) => (
            <optgroup key={shelf.id} label={`${room.name} › ${rack.name} › ${shelf.name}`}>
              {shelf.boxes.map((b) => {
                const taken = isTaken?.(b) ?? false;
                return (
                  <option key={b.id} value={b.id} disabled={taken}>
                    {b.code}
                    {b.description ? ` — ${b.description}` : ""}
                    {taken ? " (already listed)" : ""}
                  </option>
                );
              })}
            </optgroup>
          )),
        ),
      )}
    </>
  );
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
              <BoxOptions tree={tree.data} />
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
        <IconButton
          icon="edit"
          label={`Rename ${label} ${value}`}
          onClick={() => {
            setDraft(value);
            setEditing(true);
          }}
        />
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

/**
 * A one-field form for adding a named record. With `onCancel` it is a temporary
 * form: it takes focus, and Cancel or Escape closes it.
 */
export function AddByName({
  label,
  placeholder,
  onAdd,
  onCancel,
}: {
  label: string;
  placeholder?: string;
  onAdd: (name: string) => Promise<void>;
  onCancel?: () => void;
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
        autoFocus={Boolean(onCancel)}
        onChange={(event) => setName(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === "Escape") onCancel?.();
        }}
      />
      <button type="submit" className="secondary" disabled={action.pending || !name.trim()}>
        Add
      </button>
      {onCancel && (
        <button type="button" className="secondary" onClick={onCancel}>
          Cancel
        </button>
      )}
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
  plus: <path d="M12 5v14M5 12h14" />,
  // A framed landscape: an Item's picture.
  image: (
    <>
      <rect x="3" y="4" width="18" height="16" rx="2" />
      <circle cx="9" cy="10" r="2" />
      <path d="M21 16l-5-5-9 9" />
    </>
  ),
  // An arrow turning down and right into a nested level: move under another parent.
  move: (
    <>
      <path d="M6 4v9a3 3 0 0 0 3 3h11" />
      <path d="M16 12l4 4-4 4" />
    </>
  ),
  // A building: Room.
  room: (
    <>
      <path d="M3 21h18" />
      <path d="M5 21V9l7-5 7 5v12" />
      <path d="M10 21v-5h4v5" />
    </>
  ),
  // A shelving unit: Rack.
  rack: (
    <>
      <rect x="5" y="3" width="14" height="18" rx="1" />
      <path d="M5 9h14M5 15h14" />
    </>
  ),
  // A single plank on brackets: Shelf.
  shelf: (
    <>
      <rect x="3" y="8" width="18" height="4" rx="1" />
      <path d="M6 12v6M18 12v6" />
    </>
  ),
};

type IconName = keyof typeof ICONS;

function Icon({ name, size = 20 }: { name: IconName; size?: number }) {
  return (
    <svg
      viewBox="0 0 24 24"
      width={size}
      height={size}
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {ICONS[name]}
    </svg>
  );
}

export type Level = "room" | "rack" | "shelf";

const LEVEL_NAMES: Record<Level, string> = { room: "Room", rack: "Rack", shelf: "Shelf" };

/** Marks what kind of location a name refers to; the level shows as a tooltip. */
export function LevelIcon({ level, size = 18 }: { level: Level; size?: number }) {
  return (
    <span
      className="level-icon"
      role="img"
      aria-label={LEVEL_NAMES[level]}
      data-tooltip={LEVEL_NAMES[level]}
    >
      <Icon name={level} size={size} />
    </span>
  );
}

/** URL of a Room, Rack, or Shelf on the Locations page, which scrolls to and highlights it. */
export function locationUrl(level: Level, id: number): string {
  return `/locations?focus=${level}-${id}`;
}

/**
 * A Box's resolved location: Room › Rack › Shelf, each marked with its level icon.
 * Each step links up the hierarchy to that location, unless `linked` is false
 * (needed when the trail sits inside another link, which cannot nest).
 */
export function LocationTrail({ box, linked = true }: { box: BoxSummary; linked?: boolean }) {
  const { room, rack, shelf } = box.location;
  const steps: [Level, number, string][] = [
    ["room", room.id, room.name],
    ["rack", rack.id, rack.name],
    ["shelf", shelf.id, shelf.name],
  ];
  return (
    <span className="trail">
      {steps.map(([level, id, name], index) => (
        <span key={level} className="trail__step">
          {index > 0 && (
            <span className="trail__sep" aria-hidden="true">
              ›
            </span>
          )}
          <LevelIcon level={level} size={14} />
          {linked ? (
            <Link
              className="trail__link"
              to={locationUrl(level, id)}
              aria-label={`${LEVEL_NAMES[level]} ${name}`}
            >
              {name}
            </Link>
          ) : (
            <span>{name}</span>
          )}
        </span>
      ))}
    </span>
  );
}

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
  icon: IconName;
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
      <Icon name={icon} />
    </button>
  );
}

/**
 * An Item's picture as a square thumbnail, or a blank placeholder of the same
 * size so rows stay aligned. Decorative by default (`alt=""`), because the Item
 * name sits next to it; pass `alt` where the picture stands alone.
 */
export function ItemThumb({
  url,
  size = 48,
  alt = "",
}: {
  url: string | null;
  size?: number;
  alt?: string;
}) {
  const style = { width: size, height: size };
  if (!url)
    return (
      <span className="thumb thumb--empty" style={style} aria-hidden="true">
        <Icon name="image" size={Math.round(size * 0.45)} />
      </span>
    );
  return (
    <img
      className="thumb"
      style={style}
      src={url}
      alt={alt}
      width={size}
      height={size}
      loading="lazy"
      decoding="async"
    />
  );
}
