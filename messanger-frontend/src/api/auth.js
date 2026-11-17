import { http } from "./http";

export async function login(username, password) {
  const { data } = await http.post("/api/login", { username, password });
  return { token: data.token, user: data.user };
}

export async function logout() {
  await http.post("/api/logout");
}
