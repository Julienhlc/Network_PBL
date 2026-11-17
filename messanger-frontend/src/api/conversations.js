import { http } from "./http";

export async function listConversations() {
  const { data } = await http.get("/api/conversations");
  return data.conversations;
}

export async function createDirectConversation(username) {
  const { data } = await http.post("/api/conversations/direct", { username });
  return data.conversation;
}

export async function leaveGroup(groupId) {
  await http.post(`/api/groups/${groupId}/leave`);
}
