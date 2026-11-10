export async function login(username, password) {
  await new Promise((r) => setTimeout(r, 500));
  if (username && password) {
    return { token: "fake-jwt", user: { id: 1, username } };
  }
  throw new Error("Invalid credentials");
}