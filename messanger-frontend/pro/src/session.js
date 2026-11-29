// Keep the session token in a cookie so a page refresh does not log the
// user out. The cookie is first-party to this site only, HTTPS-only and
// never sent cross-site. It is not HttpOnly (JavaScript needs the token for
// the Bearer header and the WebSocket handshake).
const COOKIE_NAME = "airmes_session";
const MAX_AGE_SECONDS = 30 * 24 * 60 * 60;

function secureAttribute() {
  return window.location.protocol === "https:" ? "; Secure" : "";
}

export function saveSessionToken(token) {
  document.cookie =
    `${COOKIE_NAME}=${encodeURIComponent(token)}; Path=/; Max-Age=${MAX_AGE_SECONDS}` +
    `; SameSite=Strict${secureAttribute()}`;
}

export function readSessionToken() {
  const entry = document.cookie
    .split("; ")
    .find((item) => item.startsWith(`${COOKIE_NAME}=`));
  return entry ? decodeURIComponent(entry.slice(COOKIE_NAME.length + 1)) : null;
}

export function clearSessionToken() {
  document.cookie = `${COOKIE_NAME}=; Path=/; Max-Age=0; SameSite=Strict${secureAttribute()}`;
}
