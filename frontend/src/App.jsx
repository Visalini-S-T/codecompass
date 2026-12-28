import { useEffect, useState } from "react";
import { request, setToken, clearToken, getToken } from "./api";

export default function App() {
  const [user, setUser] = useState(null);
  const [checking, setChecking] = useState(!!getToken());
  const [mode, setMode] = useState("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  // On page load: if a token is saved, find out who it belongs to
  useEffect(() => {
    if (!getToken()) return;
    request("/auth/me")
      .then(setUser)
      .catch(() => clearToken())
      .finally(() => setChecking(false));
  }, []);

  async function submit(e) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const data = await request(`/auth/${mode}`, {
        method: "POST",
        body: { email, password },
      });
      setToken(data.access_token);
      setUser(await request("/auth/me"));
      setPassword("");
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  function logout() {
    clearToken();
    setUser(null);
  }

  if (checking) return <p className="center">Loading...</p>;

  if (user) {
    return (
      <div className="card">
        <h1>CodeCompass</h1>
        <p>Logged in as <strong>{user.email}</strong></p>
        <p className="muted">The repo dashboard comes next.</p>
        <button onClick={logout}>Log out</button>
      </div>
    );
  }

  return (
    <div className="card">
      <h1>CodeCompass</h1>
      <h2>{mode === "login" ? "Log in" : "Create account"}</h2>
      <form onSubmit={submit}>
        <input
          type="email"
          placeholder="Email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          required
        />
        <input
          type="password"
          placeholder="Password (8+ characters)"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          required
        />
        {error && <p className="error">{error}</p>}
        <button type="submit" disabled={busy}>
          {busy ? "Please wait..." : mode === "login" ? "Log in" : "Sign up"}
        </button>
      </form>
      <p className="muted">
        {mode === "login" ? "New here?" : "Already have an account?"}{" "}
        <a
          href="#"
          onClick={(e) => {
            e.preventDefault();
            setError("");
            setMode(mode === "login" ? "signup" : "login");
          }}
        >
          {mode === "login" ? "Create an account" : "Log in"}
        </a>
      </p>
    </div>
  );
}