import { describe, expect, it } from "vitest";

import { droppedImage, fitWithin } from "./image";

describe("fitWithin", () => {
  it("scales the longest side down to the limit, keeping the aspect ratio", () => {
    expect(fitWithin(4000, 3000, 480)).toEqual({ width: 480, height: 360 });
    expect(fitWithin(3000, 4000, 480)).toEqual({ width: 360, height: 480 });
  });

  it("never enlarges a small image", () => {
    expect(fitWithin(200, 100, 480)).toEqual({ width: 200, height: 100 });
  });

  it("keeps very thin images at least one pixel wide", () => {
    expect(fitWithin(10000, 5, 480)).toEqual({ width: 480, height: 1 });
  });
});

function drop(data: Record<string, string>, files: File[] = []) {
  return { files, getData: (type: string) => data[type] ?? "" };
}

describe("droppedImage", () => {
  it("prefers an image file", () => {
    const photo = new File(["x"], "photo.jpg", { type: "image/jpeg" });
    const notes = new File(["x"], "notes.txt", { type: "text/plain" });
    expect(droppedImage(drop({}, [notes, photo]))).toEqual({ file: photo });
  });

  it("takes the picture's src from a web page rather than the link around it", () => {
    const data = drop({
      "text/html":
        '<a href="https://shop.example/p/1"><img alt="x" src="https://cdn.example/r.jpg?w=1&amp;h=2"></a>',
      "text/uri-list": "https://shop.example/p/1",
    });
    expect(droppedImage(data)).toEqual({ url: "https://cdn.example/r.jpg?w=1&h=2" });
  });

  it("falls back to the dropped address, skipping uri-list comments", () => {
    const data = drop({ "text/uri-list": "# comment\r\nhttps://cdn.example/r.png" });
    expect(droppedImage(data)).toEqual({ url: "https://cdn.example/r.png" });
    expect(droppedImage(drop({ "text/plain": " data:image/png;base64,AAAA " }))).toEqual({
      url: "data:image/png;base64,AAAA",
    });
  });

  it("ignores files that are not images and addresses that are not web or image data", () => {
    const pdf = new File(["x"], "sheet.pdf", { type: "application/pdf" });
    expect(droppedImage(drop({ "text/plain": "10k resistor" }, [pdf]))).toBeNull();
    expect(droppedImage(drop({ "text/uri-list": "file:///home/me/r.png" }))).toBeNull();
    expect(droppedImage(drop({ "text/plain": "javascript:alert(1)" }))).toBeNull();
  });
});
