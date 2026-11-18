export const MAX_IMAGE_BYTES = 5 * 1024 * 1024;
export const ACCEPTED_IMAGE_TYPES = ["image/jpeg", "image/png", "image/webp"];
const MAX_DIMENSION = 1600;

/**
 * Shrink an image before upload to save storage and AWS outbound traffic.
 *
 * Images whose longest side exceeds 1600 px are scaled down and re-encoded
 * as WebP (quality 0.8), or JPEG (0.85) when the browser cannot produce
 * WebP. Smaller images are sent unchanged; nothing is ever enlarged. When
 * re-encoding would produce a heavier file, the original is kept.
 */
export async function prepareImageForUpload(file) {
  if (!ACCEPTED_IMAGE_TYPES.includes(file.type)) {
    throw new Error("Only JPEG, PNG and WebP images are supported.");
  }

  const bitmap = await createImageBitmap(file);
  const longestSide = Math.max(bitmap.width, bitmap.height);
  if (longestSide <= MAX_DIMENSION) {
    bitmap.close();
    return checkSize({ blob: file, filename: file.name });
  }

  const scale = MAX_DIMENSION / longestSide;
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(bitmap.width * scale);
  canvas.height = Math.round(bitmap.height * scale);
  canvas.getContext("2d").drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  bitmap.close();

  let blob = await canvasToBlob(canvas, "image/webp", 0.8);
  if (blob?.type !== "image/webp") {
    blob = await canvasToBlob(canvas, "image/jpeg", 0.85);
  }
  if (!blob) {
    throw new Error("This image could not be processed.");
  }
  if (blob.size >= file.size) {
    // Re-encoding did not save bytes (already well compressed): what matters
    // for storage and outbound traffic is the size, so keep the original.
    return checkSize({ blob: file, filename: file.name });
  }
  const extension = blob.type === "image/webp" ? ".webp" : ".jpg";
  return checkSize({ blob, filename: replaceExtension(file.name, extension) });
}

function canvasToBlob(canvas, type, quality) {
  return new Promise((resolve) => canvas.toBlob(resolve, type, quality));
}

function replaceExtension(filename, extension) {
  const base = filename.replace(/\.[^./\\]+$/, "") || "image";
  return `${base}${extension}`;
}

function checkSize(prepared) {
  if (prepared.blob.size > MAX_IMAGE_BYTES) {
    throw new Error("Image is larger than 5 MiB, even after resizing.");
  }
  return prepared;
}
