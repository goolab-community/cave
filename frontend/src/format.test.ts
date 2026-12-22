import { describe, expect, it } from "vitest";

import type { BoxSummary, Category, StockUnit } from "./api";
import {
  boxLabel,
  categoryLabel,
  categoryParentChoices,
  formatDollars,
  hasStock,
  isWebUrl,
  linkHost,
  mergeLinks,
  quantityError,
  specSummary,
} from "./format";

const pieces: StockUnit = { id: 1, code: "pcs", name: "Pieces", continuous: false };
const metres: StockUnit = { id: 2, code: "m", name: "Metres", continuous: true };

const box: BoxSummary = {
  id: 1,
  code: "B017",
  description: "SMD resistors",
  mixed: true,
  removed_at: null,
  location: {
    room: { id: 1, name: "Main lab" },
    rack: { id: 1, room_id: 1, name: "R2" },
    shelf: { id: 1, rack_id: 1, name: "S3" },
  },
};

describe("quantityError", () => {
  it("accepts whole numbers for count units", () => {
    expect(quantityError("84", pieces)).toBeNull();
    expect(quantityError("4.0", pieces)).toBeNull();
  });

  it("rejects fractions for count units", () => {
    expect(quantityError("1.5", pieces)).toBe("Pieces are counted in whole numbers");
  });

  it("accepts decimals for continuous units", () => {
    expect(quantityError("12.5", metres)).toBeNull();
    expect(quantityError("0.1234567", metres)).toBe("Use at most 6 decimal places");
  });

  it("rejects negative, blank, and optionally zero input", () => {
    expect(quantityError("-1", pieces)).not.toBeNull();
    expect(quantityError("", pieces)).not.toBeNull();
    expect(quantityError("0", pieces)).toBeNull();
    expect(quantityError("0", pieces, { allowZero: false })).not.toBeNull();
  });
});

describe("location formatting", () => {
  it("labels a box and compartment", () => {
    expect(boxLabel(box, { id: 4, name: "C4" })).toBe("B017 · C4");
    expect(boxLabel(box)).toBe("B017");
  });
});

describe("helpers", () => {
  it("summarises specifications and stock", () => {
    expect(
      specSummary([
        { name: "Value", value: "10 kΩ" },
        { name: "Package", value: "0805" },
      ]),
    ).toBe("10 kΩ · 0805");
    expect(hasStock("0")).toBe(false);
    expect(hasStock("0.5")).toBe(true);
  });
});

describe("links", () => {
  it("accepts only http(s) web addresses", () => {
    expect(isWebUrl("https://www.lcsc.com/product-detail/C17414.html")).toBe(true);
    expect(isWebUrl(" http://example.com ")).toBe(true);
    expect(isWebUrl("javascript:alert(1)")).toBe(false);
    expect(isWebUrl("ftp://example.com/a.pdf")).toBe(false);
    expect(isWebUrl("www.example.com")).toBe(false);
  });

  it("suggests a shop name from the host", () => {
    expect(linkHost("https://www.mouser.com/ProductDetail/x")).toBe("mouser.com");
    expect(linkHost("not a url")).toBe("");
  });
});

describe("category tree", () => {
  const category = (id: number, parent_id: number | null, path: string[]): Category => ({
    id,
    name: path[path.length - 1],
    parent_id,
    path,
  });
  const passives = category(1, null, ["Passives"]);
  const resistors = category(2, 1, ["Passives", "Resistors"]);
  const smd = category(3, 2, ["Passives", "Resistors", "SMD"]);
  const tools = category(4, null, ["Tools"]);
  const all = [passives, resistors, smd, tools];
  const ids = (categories: Category[]) => categories.map((c) => c.id);

  it("labels a category with its full path", () => {
    expect(categoryLabel(smd)).toBe("Passives › Resistors › SMD");
  });

  it("offers parents with room for one more level", () => {
    expect(ids(categoryParentChoices(all))).toEqual([1, 2, 4]);
  });

  it("never offers a category's own subtree, or a parent too deep for it", () => {
    expect(ids(categoryParentChoices(all, tools))).toEqual([1, 2]);
    expect(ids(categoryParentChoices(all, smd))).toEqual([1, 2, 4]);
    expect(ids(categoryParentChoices(all, resistors))).toEqual([1, 4]);
    expect(ids(categoryParentChoices(all, passives))).toEqual([]);
  });
});

describe("marketplace links from a product page", () => {
  const empty = { name: "", url: "" };
  const lcsc = { name: "LCSC", url: "https://www.lcsc.com/product-detail/C25804.html" };
  const mouser = { name: "Mouser", url: "https://www.mouser.com/x" };

  it("fills the first empty row", () => {
    expect(mergeLinks([mouser, empty, empty], [lcsc])).toEqual([mouser, lcsc, empty]);
  });

  it("updates a row that already has the same link", () => {
    const unnamed = { name: "", url: lcsc.url };
    expect(mergeLinks([unnamed, empty, empty], [lcsc])).toEqual([lcsc, empty, empty]);
  });

  it("drops links when every row is used", () => {
    expect(mergeLinks([mouser, mouser, mouser], [lcsc])).toEqual([mouser, mouser, mouser]);
  });
});

describe("dollar amounts", () => {
  it("shows cents, and more digits below one cent", () => {
    expect(formatDollars("1.00")).toBe("$1.00");
    expect(formatDollars("0.25")).toBe("$0.25");
    expect(formatDollars("0.00123")).toBe("$0.0012");
    expect(formatDollars("0")).toBe("$0.00");
  });
});
