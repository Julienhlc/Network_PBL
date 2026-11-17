// Backend addresses come from Vite environment files (.env.development,
// .env.production). Nothing here may hard-code a deployment domain.
export const API_URL = import.meta.env.VITE_API_URL;
export const WS_URL = import.meta.env.VITE_WS_URL;

if (!API_URL || !WS_URL) {
  throw new Error(
    "VITE_API_URL and VITE_WS_URL must be defined (see .env.production.example).",
  );
}
