import { fetchImageBlob } from "../api/messages";

// Each image is downloaded once per session. Re-renders reuse the object URL,
// and concurrent requests for the same message share one download. This is
// the main lever on AWS outbound traffic cost.
const objectUrls = new Map();
const pending = new Map();

export function getCachedImageUrl(messageId) {
  return objectUrls.get(messageId) || null;
}

export function loadImageUrl(message) {
  const messageId = message.id;
  if (objectUrls.has(messageId)) {
    return Promise.resolve(objectUrls.get(messageId));
  }
  if (pending.has(messageId)) {
    return pending.get(messageId);
  }
  const request = fetchImageBlob(message.image.url)
    .then((blob) => {
      const objectUrl = URL.createObjectURL(blob);
      objectUrls.set(messageId, objectUrl);
      return objectUrl;
    })
    .finally(() => {
      pending.delete(messageId);
    });
  pending.set(messageId, request);
  return request;
}

export function forgetImage(messageId) {
  const objectUrl = objectUrls.get(messageId);
  if (objectUrl) {
    URL.revokeObjectURL(objectUrl);
    objectUrls.delete(messageId);
  }
}

export function clearImageCache() {
  for (const objectUrl of objectUrls.values()) {
    URL.revokeObjectURL(objectUrl);
  }
  objectUrls.clear();
  pending.clear();
}
