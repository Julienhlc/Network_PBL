import { useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { login } from "../api/auth";
import { errorMessage } from "../api/http";
import { useChatStore } from "../store/useChatStore";
import "./LoginPage.css";
import logoUrl from "../assets/logo.png";

function LoginPage() {
  const navigate = useNavigate();
  const session = useChatStore((state) => state.session);
  const sessionNotice = useChatStore((state) => state.sessionNotice);
  const startSession = useChatStore((state) => state.startSession);

  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(event) {
    event.preventDefault();

    if (!username.trim() || !password) {
      setError("Please enter your username and password! ♡");
      return;
    }

    setSubmitting(true);
    setError("");
    try {
      const { token, user } = await login(username.trim(), password);
      setPassword("");
      startSession(token, user);
      navigate("/messenger");
    } catch (loginError) {
      setError(errorMessage(loginError));
    } finally {
      setSubmitting(false);
    }
  }

  if (session) {
    return <Navigate to="/messenger" replace />;
  }

  return (
    <main className="login-page">
      <div className="sparkle sparkle-one">✧</div>
      <div className="sparkle sparkle-two">✦</div>
      <div className="sparkle sparkle-three">✧</div>

      <section className="welcome-section">
        <img className="welcome-logo" src={logoUrl} alt="AirMes" />
        <p className="welcome-text">
          WELCOME
          <br />
          TO MESSENGER
        </p>
      </section>

      <section className="auth-section">
        <div className="auth-card">
          <h1 className="auth-title">SIGN IN</h1>

          <form onSubmit={handleSubmit}>
            <label htmlFor="username">username</label>
            <input
              id="username"
              type="text"
              placeholder="your username"
              autoComplete="username"
              value={username}
              onChange={(event) => setUsername(event.target.value)}
              required
            />

            <label htmlFor="password">password</label>
            <input
              id="password"
              type="password"
              placeholder="your password"
              autoComplete="current-password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              required
            />

            {(error || sessionNotice) && (
              <p className="auth-error" role="alert">
                {error || sessionNotice}
              </p>
            )}

            <button className="login-button" type="submit" disabled={submitting}>
              {submitting ? "..." : "LOGIN"}
            </button>
          </form>
        </div>

        <p className="auth-info">
          ACCOUNTS ARE CREATED BY THE ADMINISTRATOR ♡
        </p>
      </section>
    </main>
  );
}

export default LoginPage;