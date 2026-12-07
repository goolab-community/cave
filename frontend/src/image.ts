/** Longest side, in pixels, of an uploaded Item image: sharp at 240 CSS px on 2× screens. */
export const IMAGE_MAX_SIDE = 480;
/** Upload limit enforced by the API (`MAX_IMAGE_BYTES`). */
export const IMAGE_MAX_BYTES = 256 * 1024;

/** Scale `width` × `height` down (never up) so the longest side is at most `max`. */
export function fitWithin(
  width: number,
  height: number,
  max: number,
): { width: number; height: number } {
  const scale = Math.min(1, max / Math.max(width, height));
  return {
    width: Math.max(1, Math.round(width * scale)),
    height: Math.max(1, Math.round(height * scale)),
  };
}

function encode(canvas: HTMLCanvasElement, type: string, quality: number): Promise<Blob | null> {
  return new Promise((resolve) => canvas.toBlob(resolve, type, quality));
}

/**
 * Shrink a photo in the browser before upload: WebP (JPEG where the browser
 * cannot encode WebP), longest side `IMAGE_MAX_SIDE`, typically 10–40 KB.
 */
export async function shrinkImage(file: Blob): Promise<Blob> {
  let bitmap: ImageBitmap;
  try {
    // Applies the camera's EXIF orientation, so phone photos stay upright.
    bitmap = await createImageBitmap(file);
  } catch {
    throw new Error("This file cannot be read as an image; try a JPEG, PNG, or WebP.");
  }
  const { width, height } = fitWithin(bitmap.width, bitmap.height, IMAGE_MAX_SIDE);
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const context = canvas.getContext("2d");
  if (!context) throw new Error("This browser cannot resize images.");
  // White behind transparent areas, which JPEG cannot keep.
  context.fillStyle = "#fff";
  context.fillRect(0, 0, width, height);
  context.drawImage(bitmap, 0, 0, width, height);
  bitmap.close();

  for (const quality of [0.8, 0.6, 0.4]) {
    let blob = await encode(canvas, "image/webp", quality);
    if (blob?.type !== "image/webp") blob = await encode(canvas, "image/jpeg", quality);
    if (blob && blob.size <= IMAGE_MAX_BYTES) return blob;
  }
  throw new Error("The image is still too large after resizing.");
}

/** What was dropped on the picture: an image file, or the address of a picture. */
export type DroppedImage = { file: File } | { url: string } | null;

/** The parts of a drop event's `DataTransfer` used here (readable only during the drop). */
interface DropData {
  files: ArrayLike<File>;
  getData(type: string): string;
}

function imageAddress(value: string): string | null {
  const url = value.trim();
  return /^(https?:\/\/|data:image\/)/i.test(url) ? url : null;
}

function decodeEntities(text: string): string {
  return text
    .replace(/&quot;/g, '"')
    .replace(/&#39;/g, "'")
    .replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">")
    .replace(/&amp;/g, "&");
}

/**
 * Find the picture in a drop: an image file (from the desktop, or one a browser
 * attaches), else the `src` of an image dragged from a web page (its HTML), else
 * a dropped image address. The page's own link (uri-list) comes after the `src`,
 * because dragging a linked image gives the link target there, not the picture.
 */
export function droppedImage(data: DropData): DroppedImage {
  const file = Array.from(data.files).find((f) => f.type.startsWith("image/"));
  if (file) return { file };
  const src = /<img\b[^>]*?\ssrc\s*=\s*(["'])(.*?)\1/i.exec(data.getData("text/html"));
  const candidates = [
    src ? decodeEntities(src[2]) : "",
    ...data
      .getData("text/uri-list")
      .split(/\r?\n/)
      .filter((line) => !line.startsWith("#")),
    data.getData("text/plain"),
  ];
  for (const candidate of candidates) {
    const url = imageAddress(candidate);
    if (url) return { url };
  }
  return null;
}
