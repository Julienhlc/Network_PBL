import axios from "axios";
import { API_URL } from "./config";
import { useChatStore } from "../store/useChatStore";

export const http = axios.create({
  baseURL: API_URL,
  headers: { Accept: "application/json" },
});

http.interceptors.request.use((request) => {
  const token = useChatStore.getState().session?.token;
  if (token) {
    request.headers.Authorization = `Bearer ${token}`;
  }
  return request;
});

http.interceptors.response.use(
  (response) => response,
  (error) => {
    const isLogin = error.config?.url === "/api/login";
    if (error.response?.status === 401 && !isLogin) {
      // The session no longer exists on the server (logout or restart).
      useChatStore.getState().endSession("Your session expired. Please log in again.");
    }
    return Promise.reject(error);
  },
);

export function errorMessage(error) {
  return (
    error?.response?.data?.error ||
    error?.message ||
    "An unexpected error occurred."
  );
}
