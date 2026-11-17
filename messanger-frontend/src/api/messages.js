import { http } from "./http";

export async function getMessages(conversationId) {
  const { data } = await http.get(`/api/conversations/${conversationId}/messages`);
  return data.messages;
}

export async function sendTextMessage(conversationId, content) {
  const { data } = await http.post(`/api/conversations/${conversationId}/messages`, {
    content,
  });
  return data.message;
}

// The backend expects the raw image bytes as the request body (no multipart,
// no base64) and validates Content-Type against the bytes.
export async function sendImageMessage(conversationId, blob, filename) {
  const headers = { "Content-Type": blob.type };
  if (filename) {
    headers["X-Filename"] = asciiHeaderValue(filename);
  }
  const { data } = await http.post(
    `/api/conversations/${conversationId}/images`,
    blob,
    { headers },
  );
  return data.message;
}

export async function fetchImageBlob(imageUrl) {
  const { data } = await http.get(imageUrl, { responseType: "blob" });
  return data;
}

// HTTP header values must be ISO-8859-1; keep the display name readable.
function asciiHeaderValue(value) {
  return value.normalize("NFKD").replace(/[^\x20-\x7e]/g, "").trim() || "image";
}
