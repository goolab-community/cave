import { describe, expect, it } from "vitest";

import type { BoxSummary, StockUnit } from "./api";
import {
  boxLabel,
  hasStock,
  isWebUrl,
  linkHost,
  quantityError,
  shelfPath,
  specSummary,
} from "./format";

const pieces: StockUnit = { id: 1, code: "pcs", name: "Pieces", continuous: false };
const metres: StockUnit = { id: 2, code: "m", name: "Metres", continuous: true };

const box: BoxSummary = {
  id: 1,
  code: "B017",
  description: "SMD resistors",
  mixed: true,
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
  it("describes the shelf path and box", () => {
    expect(shelfPath(box)).toBe("Main lab › R2 › S3");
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
