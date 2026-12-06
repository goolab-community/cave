import { type FormEvent, useEffect, useState } from "react";

import { api, type Box, type RoomTree, type ShelfTree, useApi } from "../api";
import { AddByName, EditableName, LevelIcon, Status, useAction } from "../components";
import { Link, useLocation } from "../router";

/** Room, Rack, Shelf, and Box administration. */
export function LocationsPage() {
  const tree = useApi<RoomTree[]>("/locations");
  const reload = tree.reload;
  // ?focus=rack-2 comes from a location trail; scroll to that Room, Rack, or Shelf.
  const focus = useLocation().params.get("focus");
  const loaded = Boolean(tree.data);

  useEffect(() => {
    if (loaded && focus) {
      document.getElementById(focus)?.scrollIntoView({ block: "center" });
    }
  }, [loaded, focus]);

  const focusClass = (id: string, base: string) => (id === focus ? `${base} focused` : base);

  return (
    <div className="stack">
      <header className="page-head">
        <h1>Locations</h1>
      </header>
      <Status loading={tree.loading && !tree.data} error={tree.error}>
        {tree.data?.length === 0 && (
          <p className="muted">Start by adding the room that holds your racks.</p>
        )}
        {tree.data?.map((room) => (
          <section
            key={room.id}
            id={`room-${room.id}`}
            className={focusClass(`room-${room.id}`, "card stack")}
          >
            <h2 className="level-heading">
              <LevelIcon level="room" size={20} />
              <EditableName
                label="room"
                value={room.name}
                onSave={async (name) => {
                  await api.patch(`/rooms/${room.id}`, { name });
                  reload();
                }}
              />
            </h2>
            {room.racks.map((rack) => (
              <div
                key={rack.id}
                id={`rack-${rack.id}`}
                className={focusClass(`rack-${rack.id}`, "rack stack")}
              >
                <h3 className="level-heading">
                  <LevelIcon level="rack" />
                  <EditableName
                    label="rack"
                    value={rack.name}
                    onSave={async (name) => {
                      await api.patch(`/racks/${rack.id}`, { name });
                      reload();
                    }}
                  />
                </h3>
                {rack.shelves.map((shelf) => (
                  <ShelfSection
                    key={shelf.id}
                    shelf={shelf}
                    focused={focus === `shelf-${shelf.id}`}
                    onChange={reload}
                  />
                ))}
                <AddByName
                  label="New shelf ID"
                  placeholder="Shelf ID, e.g. S1"
                  onAdd={async (name) => {
                    await api.post("/shelves", { rack_id: rack.id, name });
                    reload();
                  }}
                />
              </div>
            ))}
            <AddByName
              label="New rack ID"
              placeholder="Rack ID, e.g. R1"
              onAdd={async (name) => {
                await api.post("/racks", { room_id: room.id, name });
                reload();
              }}
            />
          </section>
        ))}
        <section className="card stack">
          <h2>Add a room</h2>
          <AddByName
            label="New room name"
            placeholder="Room name"
            onAdd={async (name) => {
              await api.post("/rooms", { name });
              reload();
            }}
          />
        </section>
      </Status>
    </div>
  );
}

function ShelfSection({
  shelf,
  focused,
  onChange,
}: {
  shelf: ShelfTree;
  focused: boolean;
  onChange: () => void;
}) {
  const [adding, setAdding] = useState(false);
  return (
    <div id={`shelf-${shelf.id}`} className={focused ? "shelf stack focused" : "shelf stack"}>
      <h4 className="level-heading">
        <LevelIcon level="shelf" />
        <EditableName
          label="shelf"
          value={shelf.name}
          onSave={async (name) => {
            await api.patch(`/shelves/${shelf.id}`, { name });
            onChange();
          }}
        />
      </h4>
      {shelf.boxes.length > 0 && (
        <ul className="box-list">
          {shelf.boxes.map((box) => (
            <li key={box.id}>
              <Link to={`/boxes/${encodeURIComponent(box.code)}`}>
                <strong>{box.code}</strong>
              </Link>{" "}
              <span>{box.description}</span>
              {box.mixed && <span className="badge">Mixed</span>}
            </li>
          ))}
        </ul>
      )}
      {adding ? (
        <NewBox
          shelfId={shelf.id}
          onDone={() => {
            setAdding(false);
            onChange();
          }}
          onCancel={() => setAdding(false)}
        />
      ) : (
        <div>
          <button type="button" className="secondary" onClick={() => setAdding(true)}>
            New Box on {shelf.name}
          </button>
        </div>
      )}
    </div>
  );
}

function NewBox({
  shelfId,
  onDone,
  onCancel,
}: {
  shelfId: number;
  onDone: () => void;
  onCancel: () => void;
}) {
  const next = useApi<{ code: string }>("/boxes/next-code");
  const [code, setCode] = useState("");
  const [description, setDescription] = useState("");
  const [mixed, setMixed] = useState(false);
  const action = useAction();

  function submit(event: FormEvent) {
    event.preventDefault();
    void action.run(async () => {
      await api.post<Box>("/boxes", {
        shelf_id: shelfId,
        code: code.trim() || null,
        description: description.trim(),
        mixed,
      });
      onDone();
    });
  }

  return (
    <form className="subform form" onSubmit={submit}>
      <label>
        Description
        <input
          value={description}
          autoFocus
          placeholder="SMD resistors"
          onChange={(event) => setDescription(event.target.value)}
        />
      </label>
      <label>
        Box ID <span className="muted">(permanent; leave blank to generate)</span>
        <input
          value={code}
          placeholder={next.data?.code ?? "Generated"}
          autoCapitalize="characters"
          spellCheck={false}
          maxLength={16}
          onChange={(event) => setCode(event.target.value.toUpperCase())}
        />
      </label>
      <label className="checkbox">
        <input
          type="checkbox"
          checked={mixed}
          onChange={(event) => setMixed(event.target.checked)}
        />
        Mixed Box (holds several different Items)
      </label>
      {action.error && <p className="notice notice--error">{action.error}</p>}
      <div className="actions">
        <button type="submit" disabled={action.pending}>
          Create Box
        </button>
        <button type="button" className="secondary" onClick={onCancel}>
          Cancel
        </button>
      </div>
    </form>
  );
}
