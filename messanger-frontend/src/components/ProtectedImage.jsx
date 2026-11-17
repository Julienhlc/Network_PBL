import { useEffect, useRef, useState } from "react";
import { getCachedImageUrl, loadImageUrl } from "../lib/imageCache";

/**
 * Show an authenticated image message. The download starts only when the
 * bubble approaches the viewport, and happens once per session thanks to
 * the shared image cache.
 */
function ProtectedImage({ message }) {
  const imageRef = useRef(null);
  const [source, setSource] = useState(() => getCachedImageUrl(message.id));
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (source) {
      return undefined;
    }
    const element = imageRef.current;
    let cancelled = false;
    const observer = new IntersectionObserver(
      (entries) => {
        if (!entries.some((entry) => entry.isIntersecting)) {
          return;
        }
        observer.disconnect();
        loadImageUrl(message)
          .then((objectUrl) => {
            if (!cancelled) setSource(objectUrl);
          })
          .catch(() => {
            if (!cancelled) setFailed(true);
          });
      },
      { rootMargin: "300px 0px" },
    );
    observer.observe(element);
    return () => {
      cancelled = true;
      observer.disconnect();
    };
  }, [message, source]);

  const filename = message.image?.filename || "image";
  return (
    <img
      ref={imageRef}
      className="message-image"
      src={source || undefined}
      alt={failed ? `Image unavailable: ${filename}` : filename}
      style={source ? undefined : { minWidth: 120, minHeight: 80 }}
    />
  );
}

export default ProtectedImage;
