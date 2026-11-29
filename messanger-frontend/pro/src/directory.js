import { create } from "zustand";
import { fetchProfilePicture, listUsers } from "./api";

// Every user's public profile, indexed by ID, so avatars can show profile
// pictures anywhere (sidebar, messages, member lists).
export const useDirectory = create((set) => ({
  usersById: {},
  setUsers: (users) => set({ usersById: Object.fromEntries(users.map((user) => [user.id, user])) }),
  upsertUser: (user) =>
    set((state) => ({ usersById: { ...state.usersById, [user.id]: { ...state.usersById[user.id], ...user } } })),
  clear: () => set({ usersById: {} }),
}));

export async function refreshDirectory() {
  useDirectory.getState().setUsers(await listUsers());
}

// Pictures are fetched with the Bearer token, once per (user, version).
const pictureUrls = new Map();
const pendingPictures = new Map();

export function cachedPictureUrl(userId, version) {
  return pictureUrls.get(`${userId}:${version}`) || null;
}

export function loadPictureUrl(userId, version) {
  const key = `${userId}:${version}`;
  if (pictureUrls.has(key)) return Promise.resolve(pictureUrls.get(key));
  if (pendingPictures.has(key)) return pendingPictures.get(key);
  const request = fetchProfilePicture(userId, version)
    .then((blob) => {
      const url = URL.createObjectURL(blob);
      pictureUrls.set(key, url);
      return url;
    })
    .finally(() => pendingPictures.delete(key));
  pendingPictures.set(key, request);
  return request;
}

export function clearPictureCache() {
  for (const url of pictureUrls.values()) URL.revokeObjectURL(url);
  pictureUrls.clear();
  pendingPictures.clear();
}
