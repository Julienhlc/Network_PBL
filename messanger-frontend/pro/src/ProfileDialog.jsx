import { useRef, useState } from "react";
import { useChatStore } from "../../src/store/useChatStore";
import { ACCEPTED_IMAGE_TYPES } from "../../src/lib/prepareImage";
import { removeProfilePicture, uploadProfilePicture } from "./api";
import Avatar from "./Avatar";
import Dialog from "./Dialog";
import { useDirectory } from "./directory";
import { describeError } from "./errors";

const PICTURE_SIZE = 256;

// Center-crop to a square and shrink to 256 px: avatars never need more.
async function prepareProfilePicture(file) {
  if (!ACCEPTED_IMAGE_TYPES.includes(file.type)) {
    throw new Error("Only JPEG, PNG and WebP images are supported.");
  }
  const bitmap = await createImageBitmap(file);
  const side = Math.min(bitmap.width, bitmap.height);
  const output = Math.min(PICTURE_SIZE, side);
  const canvas = document.createElement("canvas");
  canvas.width = output;
  canvas.height = output;
  canvas
    .getContext("2d")
    .drawImage(
      bitmap,
      (bitmap.width - side) / 2,
      (bitmap.height - side) / 2,
      side,
      side,
      0,
      0,
      output,
      output,
    );
  bitmap.close();
  const toBlob = (type, quality) =>
    new Promise((resolve) => canvas.toBlob(resolve, type, quality));
  let blob = await toBlob("image/webp", 0.85);
  if (blob?.type !== "image/webp") blob = await toBlob("image/jpeg", 0.88);
  if (!blob) throw new Error("This image could not be processed.");
  return blob;
}

function ProfileDialog({ onClose }) {
  const user = useChatStore((state) => state.session.user);
  const hasPicture = useDirectory((state) => Boolean(state.usersById[user.id]?.profile_picture));
  const inputRef = useRef(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function apply(action) {
    setBusy(true);
    setError("");
    try {
      const updated = await action();
      useDirectory.getState().upsertUser(updated);
    } catch (actionError) {
      setError(actionError instanceof Error && !actionError.isAxiosError ? actionError.message : describeError(actionError));
    } finally {
      setBusy(false);
    }
  }

  function handleFile(event) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (file) apply(async () => uploadProfilePicture(await prepareProfilePicture(file)));
  }

  const name = user.display_name || user.username;
  return (
    <Dialog
      title="Your profile"
      onClose={onClose}
      footer={
        <button className="button button-primary" type="button" onClick={onClose}>
          Done
        </button>
      }
    >
      <div className="profile-card">
        <Avatar name={name} userId={user.id} size="xxl" />
        <div className="profile-identity">
          <strong>{name}</strong>
          <span>@{user.username}</span>
        </div>
      </div>
      <div className="profile-actions">
        <button
          className="button button-secondary"
          type="button"
          disabled={busy}
          onClick={() => inputRef.current?.click()}
        >
          {busy ? "Saving…" : hasPicture ? "Change photo" : "Upload a photo"}
        </button>
        {hasPicture && (
          <button
            className="button button-ghost button-danger-text"
            type="button"
            disabled={busy}
            onClick={() => apply(removeProfilePicture)}
          >
            Remove photo
          </button>
        )}
        <input
          ref={inputRef}
          className="visually-hidden"
          type="file"
          accept={ACCEPTED_IMAGE_TYPES.join(",")}
          onChange={handleFile}
          tabIndex={-1}
        />
      </div>
      <p className="dialog-hint">JPEG, PNG or WebP. Cropped to a square and resized to 256 px.</p>
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
    </Dialog>
  );
}

export default ProfileDialog;
