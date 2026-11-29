import { useEffect, useState } from "react";
import { cachedPictureUrl, loadPictureUrl, useDirectory } from "./directory";

// Muted, deterministic colors so each person keeps the same avatar tint.
const HUES = [221, 262, 192, 152, 28, 340, 205, 290];

/**
 * Initial-based avatar. When `userId` belongs to someone with a profile
 * picture, the picture replaces the initial.
 */
function Avatar({ name, userId = null, size = "md", online = null }) {
  const label = (name || "?").trim();
  const hue = HUES[Math.abs(Number(userId) || hash(label)) % HUES.length];
  const version = useDirectory((state) =>
    userId == null ? null : state.usersById[userId]?.profile_picture || null,
  );
  const picture = usePicture(userId, version);

  return (
    <span className={`avatar avatar-${size}`} style={{ "--avatar-hue": hue }} aria-hidden="true">
      {picture ? <img src={picture} alt="" /> : label.charAt(0).toUpperCase()}
      {online !== null && <span className={`presence ${online ? "is-online" : ""}`} />}
    </span>
  );
}

function usePicture(userId, version) {
  const [loaded, setLoaded] = useState({ key: null, url: null });
  const key = version ? `${userId}:${version}` : null;
  const cached = key ? cachedPictureUrl(userId, version) : null;

  useEffect(() => {
    if (!key || cached) return undefined;
    let cancelled = false;
    loadPictureUrl(userId, version)
      .then((url) => !cancelled && setLoaded({ key, url }))
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [key, cached, userId, version]);

  if (!key) return null;
  return cached || (loaded.key === key ? loaded.url : null);
}

function hash(text) {
  let value = 0;
  for (const character of text) {
    value = (value * 31 + character.charCodeAt(0)) | 0;
  }
  return value;
}

export default Avatar;
