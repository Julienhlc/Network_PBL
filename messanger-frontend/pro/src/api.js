// API calls used only by the pro client. They share the axios instance (and
// its Bearer token interceptor) with the main client.
import { http } from "../../src/api/http";

export const REACTIONS = ["👍", "❤️", "😂", "😮", "😢"];

export async function getMe(token) {
  const { data } = await http.get("/api/me", {
    headers: { Authorization: `Bearer ${token}` },
  });
  return data.user;
}

export async function listUsers() {
  const { data } = await http.get("/api/users");
  return data.users;
}

// ---- Messages ----

export async function editMessage(messageId, content) {
  const { data } = await http.patch(`/api/messages/${messageId}`, { content });
  return data.message;
}

export async function deleteMessage(messageId) {
  await http.delete(`/api/messages/${messageId}`);
}

export async function setReaction(messageId, reaction) {
  const { data } = await http.put(`/api/messages/${messageId}/reaction`, { reaction });
  return data.message;
}

export async function removeReaction(messageId) {
  const { data } = await http.delete(`/api/messages/${messageId}/reaction`);
  return data.message;
}

// ---- Groups ----

export async function createGroup(name) {
  const { data } = await http.post("/api/groups", { name });
  return data.group;
}

export async function addGroupMember(groupId, username) {
  const { data } = await http.post(`/api/groups/${groupId}/members`, { username });
  return data.group;
}

export async function removeGroupMember(groupId, username) {
  const { data } = await http.delete(`/api/groups/${groupId}/members`, { data: { username } });
  return data.group;
}

export async function renameGroup(groupId, name) {
  const { data } = await http.post(`/api/groups/${groupId}/name`, { name });
  return data.group;
}

export async function transferGroupOwnership(groupId, username) {
  const { data } = await http.post(`/api/groups/${groupId}/owner`, { username });
  return data.group;
}

export async function leaveGroup(groupId) {
  await http.post(`/api/groups/${groupId}/leave`);
}

export async function deleteGroup(groupId) {
  await http.delete(`/api/groups/${groupId}`);
}

// ---- Profile picture ----

export async function uploadProfilePicture(blob) {
  const { data } = await http.put("/api/me/profile-picture", blob, {
    headers: { "Content-Type": blob.type },
  });
  return data.user;
}

export async function removeProfilePicture() {
  const { data } = await http.delete("/api/me/profile-picture");
  return data.user;
}

export async function fetchProfilePicture(userId, version) {
  const { data } = await http.get(
    `/api/users/${userId}/profile-picture?v=${encodeURIComponent(version)}`,
    { responseType: "blob" },
  );
  return data;
}
