import { useEffect, useState } from "react";
import { useChatStore } from "../../src/store/useChatStore";
import { getMe } from "./api";
import { clearPictureCache, useDirectory } from "./directory";
import { LogoMark } from "./icons";
import LoginView from "./LoginView";
import { clearSessionToken, readSessionToken, saveSessionToken } from "./session";
import Workspace from "./Workspace";

// Keep the cookie in sync with the in-memory session: written on login,
// removed on logout or when the server rejects the token.
useChatStore.subscribe((state, previous) => {
  if (state.session && state.session.token !== previous.session?.token) {
    saveSessionToken(state.session.token);
  }
  if (!state.session && previous.session) {
    clearSessionToken();
    clearPictureCache();
    useDirectory.getState().clear();
  }
});

function App() {
  const session = useChatStore((state) => state.session);
  const [restoring, setRestoring] = useState(() => !session && Boolean(readSessionToken()));

  useEffect(() => {
    if (!restoring) return;
    const token = readSessionToken();
    getMe(token)
      .then((user) => useChatStore.getState().startSession(token, user))
      .catch(() => {
        // Expired (logout elsewhere or server restart): sign in again.
        clearSessionToken();
      })
      .finally(() => setRestoring(false));
  }, [restoring]);

  if (restoring) {
    return (
      <div className="splash" role="status" aria-label="Restoring your session">
        <LogoMark size={40} />
        <span className="splash-bar" />
      </div>
    );
  }
  return session ? <Workspace /> : <LoginView />;
}

export default App;
