import { useEffect, useRef, useState } from "react";
import { request } from "./api";
import Overview from "./Overview";

function SourceCard({ source }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="source">
      <button className="source-head" onClick={() => setOpen(!open)}>
        <span>{source.file_path.replaceAll("\\", "/")}</span>
        <span className="muted">
          lines {source.start_line}-{source.end_line} {open ? "▲" : "▼"}
        </span>
      </button>
      {open && <pre className="snippet">{source.content}</pre>}
    </div>
  );
}

export default function Chat({ repo, onBack }) {
  const [tab, setTab] = useState("chat");
  const [messages, setMessages] = useState([]);
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const bottom = useRef(null);

  // Load saved history when the screen opens
  useEffect(() => {
    request(`/repos/${repo.id}/messages`)
      .then(setMessages)
      .catch(() => setMessages([]))
      .finally(() => setLoading(false));
  }, [repo.id]);

  // Keep the newest message in view
  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, busy, tab]);

  async function send(e) {
    e.preventDefault();
    const q = question.trim();
    if (!q || busy) return;
    setQuestion("");
    setMessages((m) => [...m, { role: "user", text: q }]);
    setBusy(true);
    try {
      const data = await request(`/repos/${repo.id}/chat`, {
        method: "POST",
        body: { question: q },
      });
      setMessages((m) => [...m, { role: "bot", text: data.answer, sources: data.sources }]);
    } catch (err) {
      setMessages((m) => [...m, { role: "bot", text: `Error: ${err.message}`, sources: [] }]);
    } finally {
      setBusy(false);
    }
  }

  async function clearChat() {
    if (!window.confirm("Delete this conversation?")) return;
    try {
      await request(`/repos/${repo.id}/messages`, { method: "DELETE" });
      setMessages([]);
    } catch (err) {
      alert(err.message);
    }
  }

  return (
    <div className="card wide chat">
      <div className="topbar">
        <div>
          <h1>{repo.url.replace("https://github.com/", "")}</h1>
          <span className="muted">Ask anything about this codebase</span>
        </div>
        <div className="actions">
          {tab === "chat" && messages.length > 0 && (
            <button className="secondary small" onClick={clearChat}>Clear chat</button>
          )}
          <button className="secondary small" onClick={onBack}>← Back</button>
        </div>
      </div>

      <div className="tabs">
        <button className={tab === "chat" ? "tab active" : "tab"} onClick={() => setTab("chat")}>
          Chat
        </button>
        <button className={tab === "overview" ? "tab active" : "tab"} onClick={() => setTab("overview")}>
          Overview &amp; guide
        </button>
      </div>

      {tab === "overview" && <Overview repo={repo} />}

      {tab === "chat" && (
        <>
          <div className="messages">
            {loading && <p className="muted">Loading conversation...</p>}
            {!loading && messages.length === 0 && (
              <p className="muted">Try: "How does shell completion work?" or "Where are options defined?"</p>
            )}
            {messages.map((m, i) => (
              <div key={i} className={`msg ${m.role}`}>
                <div className="bubble">{m.text}</div>
                {m.sources?.length > 0 && (
                  <div className="sources">
                    <div className="muted">Sources</div>
                    {m.sources.map((s, j) => (
                      <SourceCard key={j} source={s} />
                    ))}
                  </div>
                )}
              </div>
            ))}
            {busy && <p className="muted">Thinking...</p>}
            <div ref={bottom} />
          </div>

          <form className="row" onSubmit={send}>
            <input
              type="text"
              placeholder="Ask a question about the code..."
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
            />
            <button type="submit" disabled={busy}>Send</button>
          </form>
        </>
      )}
    </div>
  );
}