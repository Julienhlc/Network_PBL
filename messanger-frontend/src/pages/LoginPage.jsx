import { useState } from "react";
import { useNavigate } from "react-router-dom";
import "./LoginPage.css";

function LoginPage() {
  const navigate = useNavigate();

  const [isSignUp, setIsSignUp] = useState(false);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");

  function handleSubmit(event) {
    event.preventDefault();

    if (!username.trim() || !password) {
      alert("Please enter your username and password! ♡");
      return;
    }

    if (isSignUp && password !== confirmPassword) {
      alert("Passwords do not match! ♡");
      return;
    }

    // Демо-переход. Позже здесь будет реальный запрос к бэкенду.
    navigate("/messenger");
  }

  function switchMode() {
    setIsSignUp((previous) => !previous);
    setPassword("");
    setConfirmPassword("");
  }

  return (
    <main className="login-page">
      <div className="sparkle sparkle-one">✧</div>
      <div className="sparkle sparkle-two">✦</div>
      <div className="sparkle sparkle-three">✧</div>

      <section className="welcome-section">
        <p className="welcome-text">
          WELCOME
          <br />
          TO MESSENGER
        </p>
      </section>

      <section className="auth-section">
        <div className="auth-card">
          <h1 className="auth-title">
            {isSignUp ? "SIGN UP" : "SIGN IN"}
          </h1>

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
              autoComplete={isSignUp ? "new-password" : "current-password"}
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              required
            />

            {isSignUp && (
              <>
                <label htmlFor="confirm-password">confirm password</label>
                <input
                  id="confirm-password"
                  type="password"
                  placeholder="type password"
                  autoComplete="new-password"
                  value={confirmPassword}
                  onChange={(event) => setConfirmPassword(event.target.value)}
                  required
                />
              </>
            )}

            <button className="login-button" type="submit">
              {isSignUp ? "CREATE ACCOUNT ♡" : "LOGIN"}
            </button>
          </form>
        </div>

        <button className="signup-button" type="button" onClick={switchMode}>
          {isSignUp ? "BACK TO SIGN IN" : "SIGN UP"}
        </button>
      </section>
    </main>
  );
}

export default LoginPage;