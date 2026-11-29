import { useState } from "react";
import { login } from "../../src/api/auth";
import { describeError } from "./errors";
import { useChatStore } from "../../src/store/useChatStore";
import { FEATURES } from "./features";
import { LogoMark } from "./icons";

function LoginView() {
  const sessionNotice = useChatStore((state) => state.sessionNotice);
  const startSession = useChatStore((state) => state.startSession);

  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(event) {
    event.preventDefault();
    if (!username.trim() || !password) {
      setError("Enter your username and password.");
      return;
    }
    setSubmitting(true);
    setError("");
    try {
      const { token, user } = await login(username.trim(), password);
      setPassword("");
      startSession(token, user);
    } catch (loginError) {
      setError(describeError(loginError));
      setSubmitting(false);
    }
  }

  const message = error || sessionNotice;

  return (
    <main className="login">
      <section className="login-aside" aria-hidden="true">
        <div className="login-brand">
          <LogoMark size={32} />
          <span>AirMes</span>
        </div>
        <div className="login-pitch">
          <h2>Team messaging, without the noise.</h2>
          <p>Direct messages, group conversations and live presence in a single, focused workspace.</p>
        </div>
        <ul className="login-points">
          {FEATURES.map((feature) => (
            <li key={feature.title}>{feature.title}</li>
          ))}
        </ul>
      </section>

      <section className="login-main">
        <form className="login-card" onSubmit={handleSubmit} noValidate>
          <div className="login-card-brand">
            <LogoMark size={36} />
          </div>
          <h1>Sign in to AirMes</h1>
          <p className="login-subtitle">Use the account provided by your administrator.</p>

          <label className="field">
            <span>Username</span>
            <input
              type="text"
              autoComplete="username"
              autoCapitalize="none"
              spellCheck="false"
              value={username}
              onChange={(event) => setUsername(event.target.value)}
              autoFocus
            />
          </label>

          <label className="field">
            <span>Password</span>
            <input
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
          </label>

          {message && (
            <p className="form-error" role="alert">
              {message}
            </p>
          )}

          <button className="button button-primary button-block" type="submit" disabled={submitting}>
            {submitting ? "Signing in…" : "Sign in"}
          </button>
        </form>
        <p className="login-footnote">No public sign-up. Contact your administrator for access.</p>
      </section>
    </main>
  );
}

export default LoginView;
