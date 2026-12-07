import { useCallback, useEffect, useState } from "react";

/** Decimal quantities travel as strings so no precision is lost. */
export type Quantity = string;

/** A node in the Category tree; `path` holds the names from the top level down. */
export interface Category {
  id: number;
  name: string;
  parent_id: number | null;
  path: string[];
}

/**
 * Items using a Category directly (the total and the first few by name), and its
 * direct subcategories, which move up a level when it is removed.
 */
export interface CategoryUsage {
  total: number;
  items: { id: number; name: string; archived: boolean }[];
  subcategories: Category[];
}

export interface StockUnit {
  id: number;
  code: string;
  name: string;
  continuous: boolean;
}

export interface Specification {
  name: string;
  value: string;
}

/** A named shop page where an Item can be bought; an Item has at most three. */
export interface MarketplaceLink {
  name: string;
  url: string;
}

export const MAX_MARKETPLACE_LINKS = 3;

export interface Item {
  id: number;
  name: string;
  manufacturer_part_number: string | null;
  description: string | null;
  datasheet_url: string | null;
  marketplace_links: MarketplaceLink[];
  category: Category | null;
  stock_unit: StockUnit;
  archived: boolean;
  aliases: string[];
  specifications: Specification[];
  total_quantity: Quantity;
  placement_count: number;
}

export interface ItemPage {
  items: Item[];
  total: number;
  limit: number;
  offset: number;
}

export interface Room {
  id: number;
  name: string;
}

export interface Rack {
  id: number;
  room_id: number;
  name: string;
}

export interface Shelf {
  id: number;
  rack_id: number;
  name: string;
}

export interface Compartment {
  id: number;
  name: string;
}

export interface LocationPath {
  room: Room;
  rack: Rack;
  shelf: Shelf;
}

export interface BoxSummary {
  id: number;
  code: string;
  description: string;
  mixed: boolean;
  /** Set when the Box was removed; its ID stays reserved and it can be restored. */
  removed_at: string | null;
  location: LocationPath;
}

export interface Box extends BoxSummary {
  compartments: Compartment[];
}

export interface StockEntry {
  id: number;
  item: Pick<
    Item,
    "id" | "name" | "manufacturer_part_number" | "archived" | "stock_unit" | "specifications"
  >;
  box: BoxSummary;
  compartment: Compartment | null;
  quantity: Quantity;
}

export interface BoxDetail extends Box {
  contents: StockEntry[];
}

export interface ItemDetail extends Item {
  placements: StockEntry[];
}

export interface Adjustment {
  id: number;
  amount: Quantity;
  resulting_quantity: Quantity;
  note: string;
  created_at: string;
}

export interface SearchResult {
  item: Item;
  available: boolean;
  locations: StockEntry[];
}

export interface ShelfTree extends Shelf {
  boxes: Box[];
}

export interface RackTree extends Rack {
  shelves: ShelfTree[];
}

export interface RoomTree extends Room {
  racks: RackTree[];
}

export interface ItemInput {
  name: string;
  manufacturer_part_number: string | null;
  description: string | null;
  datasheet_url: string | null;
  marketplace_links: MarketplaceLink[];
  category_id: number | null;
  stock_unit_id: number;
  aliases: string[];
  specifications: Specification[];
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

const BASE = "/api/v1";

async function errorMessage(response: Response): Promise<string> {
  try {
    const body = await response.json();
    if (typeof body.detail === "string") return body.detail;
    if (Array.isArray(body.detail)) {
      return body.detail.map((d: { msg?: string }) => d.msg ?? "Invalid value").join("; ");
    }
  } catch {
    // Not JSON; fall through.
  }
  return response.statusText || `Request failed (${response.status})`;
}

export async function request<T>(
  path: string,
  options: { method?: string; body?: unknown; signal?: AbortSignal } = {},
): Promise<T> {
  const response = await fetch(`${BASE}${path}`, {
    method: options.method ?? (options.body === undefined ? "GET" : "POST"),
    headers: options.body === undefined ? undefined : { "Content-Type": "application/json" },
    body: options.body === undefined ? undefined : JSON.stringify(options.body),
    signal: options.signal,
  });
  if (!response.ok) throw new ApiError(response.status, await errorMessage(response));
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export const api = {
  get: <T>(path: string, signal?: AbortSignal) => request<T>(path, { signal }),
  post: <T>(path: string, body: unknown = {}) => request<T>(path, { method: "POST", body }),
  put: <T>(path: string, body: unknown) => request<T>(path, { method: "PUT", body }),
  patch: <T>(path: string, body: unknown) => request<T>(path, { method: "PATCH", body }),
  delete: (path: string) => request<void>(path, { method: "DELETE" }),
};

export interface Resource<T> {
  data: T | undefined;
  error: string | undefined;
  loading: boolean;
  reload: () => void;
  setData: (data: T) => void;
}

/** Fetch ``path`` (or nothing when null) and refetch whenever it changes. */
export function useApi<T>(path: string | null): Resource<T> {
  const [data, setData] = useState<T>();
  const [error, setError] = useState<string>();
  const [loading, setLoading] = useState(path !== null);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    if (path === null) {
      setData(undefined);
      setLoading(false);
      return;
    }
    const controller = new AbortController();
    setLoading(true);
    setError(undefined);
    api
      .get<T>(path, controller.signal)
      .then(setData)
      .catch((reason: unknown) => {
        if (controller.signal.aborted) return;
        setError(reason instanceof Error ? reason.message : String(reason));
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [path, version]);

  const reload = useCallback(() => setVersion((v) => v + 1), []);
  return { data, error, loading, reload, setData };
}
