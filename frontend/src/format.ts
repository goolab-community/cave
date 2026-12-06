import type { BoxSummary, Compartment, Quantity, Specification, StockUnit } from "./api";

export function formatQuantity(quantity: Quantity, unit: StockUnit): string {
  return `${quantity} ${unit.code}`;
}

export function hasStock(quantity: Quantity): boolean {
  return Number(quantity) > 0;
}

/** "Main lab › R1 › S1" */
export function shelfPath(box: BoxSummary): string {
  const { room, rack, shelf } = box.location;
  return `${room.name} › ${rack.name} › ${shelf.name}`;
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
