import type {
  BoxSummary,
  Category,
  Compartment,
  MarketplaceLink,
  Quantity,
  Specification,
  StockUnit,
} from "./api";

export function formatQuantity(quantity: Quantity, unit: StockUnit): string {
  return `${quantity} ${unit.code}`;
}

export function hasStock(quantity: Quantity): boolean {
  return Number(quantity) > 0;
}

/** "B017 · C4" */
export function boxLabel(box: BoxSummary, compartment?: Compartment | null): string {
  return compartment ? `${box.code} · ${compartment.name}` : box.code;
}

export function specSummary(specifications: Specification[]): string {
  return specifications.map((s) => s.value).join(" · ");
}

const MAX_DECIMALS = 6;

/**
 * Mirror of the API's quantity rules so forms can explain problems before
 * submitting. Returns an error message, or null when the input is acceptable.
 */
export function quantityError(
  input: string,
  unit: StockUnit,
  { allowZero = true }: { allowZero?: boolean } = {},
): string | null {
  const text = input.trim();
  if (!/^\d+(\.\d+)?$/.test(text)) return "Enter a non-negative number";
  if (!allowZero && Number(text) === 0) return "Enter an amount greater than zero";
  const decimals = text.includes(".") ? text.split(".")[1].replace(/0+$/, "").length : 0;
  if (!unit.continuous && decimals > 0) return `${unit.name} are counted in whole numbers`;
  if (decimals > MAX_DECIMALS) return `Use at most ${MAX_DECIMALS} decimal places`;
  return null;
}

export function quantityInputProps(unit: StockUnit) {
  return unit.continuous
    ? ({ inputMode: "decimal", step: "any" } as const)
    : ({ inputMode: "numeric", step: 1, pattern: "[0-9]*" } as const);
}

/** Mirror of the API's link rule: only http(s) web addresses are accepted. */
export function isWebUrl(input: string): boolean {
  try {
    const url = new URL(input.trim());
    return (url.protocol === "http:" || url.protocol === "https:") && url.hostname !== "";
  } catch {
    return false;
  }
}

/** "www.lcsc.com" → "lcsc.com"; used to suggest a name for a marketplace link. */
export function linkHost(input: string): string {
  try {
    return new URL(input.trim()).hostname.replace(/^www\./, "");
  } catch {
    return "";
  }
}

/**
 * Put `incoming` links into the fixed marketplace rows: a link already listed
 * (same URL) is updated in place, others take the first empty row. Links that
 * do not fit are dropped.
 */
export function mergeLinks(
  rows: MarketplaceLink[],
  incoming: MarketplaceLink[],
): MarketplaceLink[] {
  const result = rows.map((row) => ({ ...row }));
  for (const link of incoming) {
    const same = result.findIndex((row) => row.url.trim() === link.url);
    const free = result.findIndex((row) => !row.url.trim() && !row.name.trim());
    const index = same >= 0 ? same : free;
    if (index >= 0) result[index] = { ...link };
  }
  return result;
}

/** A small US dollar amount: cents, or four decimals below one cent. */
export function formatDollars(amount: string): string {
  const value = Number(amount);
  const digits = value > 0 && value < 0.01 ? 4 : 2;
  return "$" + value.toFixed(digits);
}

/** How many levels the Category tree may have; the API enforces the same limit. */
export const MAX_CATEGORY_DEPTH = 3;

/** "Passives › Resistors › SMD" */
export function categoryLabel(category: Pick<Category, "path">): string {
  return category.path.join(" › ");
}

/** The Category and all its subcategories. */
function categorySubtree(categories: Category[], root: Category): Category[] {
  const children = categories.filter((c) => c.parent_id === root.id);
  return [root, ...children.flatMap((child) => categorySubtree(categories, child))];
}

/**
 * Categories that can be the parent of a new Category, or of `moving` and its
 * subcategories: never inside itself, and never deeper than the depth limit.
 * Name clashes are left for the API to report.
 */
export function categoryParentChoices(categories: Category[], moving?: Category): Category[] {
  if (!moving) return categories.filter((c) => c.path.length < MAX_CATEGORY_DEPTH);
  const subtree = categorySubtree(categories, moving);
  const height = Math.max(...subtree.map((c) => c.path.length)) - moving.path.length + 1;
  const inside = new Set(subtree.map((c) => c.id));
  return categories.filter(
    (c) => !inside.has(c.id) && c.path.length + height <= MAX_CATEGORY_DEPTH,
  );
}
