import { useEffect, useRef, useState } from "react";
import { request } from "./api";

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
  const [messages, setMessages] = useState([]);
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const bottom = useRef(null);

  // Keep the newest message in view
  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, busy]);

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

  return (
    <div className="card wide chat">
      <div className="topbar">
        <div>
          <h1>{repo.url.replace("https://github.com/", "")}</h1>
          <span className="muted">Ask anything about this codebase</span>
        </div>
        <button className="secondary" onClick={onBack}>← Back</button>
      </div>

      <div className="messages">
        {messages.length === 0 && (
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
    </div>
  );
}