import { useEffect, useState } from "react";
import { request } from "./api";

export default function Overview({ repo }) {
  const [data, setData] = useState(null);
  const [createdAt, setCreatedAt] = useState(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    request(`/repos/${repo.id}/insights`)
      .then((r) => {
        setData(r.insights);
        setCreatedAt(r.created_at);
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, [repo.id]);

  async function generate() {
    setBusy(true);
    setError("");
    try {
      const r = await request(`/repos/${repo.id}/insights`, { method: "POST" });
      setData(r.insights);
      setCreatedAt(r.created_at);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  if (loading) return <p className="muted">Loading...</p>;

  if (!data) {
    return (
      <div>
        <p className="muted">
          Generate a short briefing for this codebase: what it does, how to run it, and which files to read first.
        </p>
        <button onClick={generate} disabled={busy}>
          {busy ? "Generating (10-20 seconds)..." : "Generate overview"}
        </button>
        {error && <p className="error">{error}</p>}
      </div>
    );
  }

  return (
    <div className="overview">
      <h3>What is this project?</h3>
      <p>{data.purpose || "Not found in the indexed files."}</p>

      {data.tech_stack.length > 0 && (
        <>
          <h3>Tech stack</h3>
          <div className="tags">
            {data.tech_stack.map((t, i) => (
              <span key={i} className="tag">{t}</span>
            ))}
          </div>
        </>
      )}

      <h3>How to run it</h3>
      {data.how_to_run.length > 0 ? (
        <ol className="guide">
          {data.how_to_run.map((s, i) => (
            <li key={i}>{s}</li>
          ))}
        </ol>
      ) : (
        <p className="muted">No run instructions were found in the indexed files.</p>
      )}

      {data.key_concepts.length > 0 && (
        <>
          <h3>Key concepts</h3>
          <ul className="guide">
            {data.key_concepts.map((c, i) => (
              <li key={i}>
                <strong>{c.name}</strong>: {c.description}
              </li>
            ))}
          </ul>
        </>
      )}

      <h3>Start here: reading order</h3>
      {data.reading_order.length > 0 ? (
        <ol className="guide">
          {data.reading_order.map((r, i) => (
            <li key={i}>
              <code className="path">{r.path}</code>
              <div className="muted">{r.why}</div>
            </li>
          ))}
        </ol>
      ) : (
        <p className="muted">No reading order could be verified against the repo files.</p>
      )}

      <p className="muted">
        Built from {data.files_indexed} indexed files
        {createdAt ? ` on ${new Date(createdAt + "Z").toLocaleString()}` : ""}.{" "}
        <button className="secondary small" onClick={generate} disabled={busy}>
          {busy ? "Regenerating..." : "Regenerate"}
        </button>
      </p>
      {error && <p className="error">{error}</p>}
    </div>
  );
}