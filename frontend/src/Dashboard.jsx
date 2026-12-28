import { useCallback, useEffect, useState } from "react";
import { request } from "./api";

const GITHUB_URL = /^https:\/\/github\.com\/[\w.-]+\/[\w.-]+?(\.git)?\/?$/;

export default function Dashboard({ user, onLogout, onOpen }) {
  const [repos, setRepos] = useState([]);
  const [url, setUrl] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    try {
      setRepos(await request("/repos"));
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  // Poll every 3 seconds, but only while something is still indexing
  const working = repos.some((r) => r.status === "PENDING" || r.status === "INDEXING");
  useEffect(() => {
    if (!working) return;
    const timer = setInterval(load, 3000);
    return () => clearInterval(timer);
  }, [working, load]);

  async function addRepo(e) {
    e.preventDefault();
    setError("");
    const clean = url.trim();
    if (!GITHUB_URL.test(clean)) {
      setError("Enter a link like https://github.com/owner/repo");
      return;
    }
    setBusy(true);
    try {
      await request("/repos", { method: "POST", body: { url: clean } });
      setUrl("");
      await load();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="card wide">
      <div className="topbar">
        <div>
          <h1>CodeCompass</h1>
          <span className="muted">{user.email}</span>
        </div>
        <button className="secondary" onClick={onLogout}>Log out</button>
      </div>

      <form className="row" onSubmit={addRepo}>
        <input
          type="text"
          placeholder="https://github.com/owner/repo"
          value={url}
          onChange={(e) => setUrl(e.target.value)}
        />
        <button type="submit" disabled={busy}>{busy ? "Adding..." : "Add repo"}</button>
      </form>
      {error && <p className="error">{error}</p>}

      <h2>Your repositories</h2>
      {loading && <p className="muted">Loading...</p>}
      {!loading && repos.length === 0 && <p className="muted">No repositories yet. Add one above.</p>}

      <ul className="repo-list">
        {repos.map((r) => (
          <li key={r.id}>
            <div>
              <div className="repo-url">{r.url.replace("https://github.com/", "")}</div>
              <div className="muted">
                {r.status === "READY" && `${r.chunk_count} chunks indexed`}
                {r.status === "FAILED" && (r.error || "Indexing failed")}
                {(r.status === "PENDING" || r.status === "INDEXING") && "Indexing, this takes about a minute..."}
              </div>
            </div>
            <div className="actions">
              <span className={`badge ${r.status.toLowerCase()}`}>{r.status}</span>
              {r.status === "READY" && (
                <button className="small" onClick={() => onOpen(r)}>Open</button>
              )}
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}