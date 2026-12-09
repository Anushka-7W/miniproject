import { useEffect, useState } from "react";

const API_BASE = import.meta.env.VITE_API_BASE || "";

export default function AgentAssignment({ sessionToken, initial }) {
  const [data, setData] = useState(initial || null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!sessionToken) return undefined;
    let alive = true;
    const load = async () => {
      try {
        const res = await fetch(`${API_BASE}/api/client/assignment`, {
          headers: { "X-Client-Session": sessionToken },
        });
        if (res.ok && alive) setData(await res.json());
      } catch {
        /* keep showing the last known result */
      }
    };
    if (!initial) load();
    const every = (initial && initial.poll_after_ms) || 15000;
    const id = setInterval(load, every);
    return () => {
      alive = false;
      clearInterval(id);
    };
  }, [sessionToken]); // eslint-disable-line react-hooks/exhaustive-deps

  const connect = async () => {
    setBusy(true);
    setError("");
    try {
      const res = await fetch(`${API_BASE}/api/client/connect`, {
        method: "POST",
        headers: { "X-Client-Session": sessionToken },
      });
      if (!res.ok) throw new Error();
      setData(await res.json());
    } catch {
      setError("Sorry, we couldn't connect you just now. Please try again or visit our office.");
    } finally {
      setBusy(false);
    }
  };

  if (!data || data.outcome === "in_progress") return null;

  const success = data.outcome === "agent_assigned";
  const box = {
    border: `1px solid ${success ? "#1d8a4e" : "#b26a00"}`,
    borderRadius: 12,
    padding: 16,
    margin: "16px 0",
  };

  return (
    <div style={box} role="status" aria-live="polite">
      <h3 style={{ margin: "0 0 8px" }}>{data.message}</h3>

      {success && data.agent && (
        <div style={{ margin: "8px 0" }}>
          <div><strong>Your agent:</strong> {data.agent.name}</div>
          {data.agent.phone && (
            <div>
              <strong>Phone:</strong>{" "}
              <a href={`tel:${data.agent.phone.replace(/\s+/g, "")}`}>{data.agent.phone}</a>
            </div>
          )}
          {data.agent.email && (
            <div>
              <strong>Email:</strong> <a href={`mailto:${data.agent.email}`}>{data.agent.email}</a>
            </div>
          )}
        </div>
      )}

      {data.next_steps && <p style={{ margin: "8px 0" }}>{data.next_steps}</p>}

      {data.can_connect && (
        <div style={{ margin: "12px 0" }}>
          <p style={{ margin: "0 0 8px", fontWeight: 600 }}>{data.connect_prompt}</p>
          <button onClick={connect} disabled={busy}>
            {busy ? "Connecting..." : "Yes, connect me with the team"}
          </button>
          {error && <p style={{ color: "#c0392b" }}>{error}</p>}
        </div>
      )}

      {data.office && (
        <div style={{ marginTop: 8 }}>
          {data.office.phone && (
            <div>
              <strong>Office:</strong>{" "}
              <a href={`tel:${data.office.phone.replace(/\s+/g, "")}`}>{data.office.phone}</a>
            </div>
          )}
          {data.office.map_url && (
            <a href={data.office.map_url} target="_blank" rel="noopener noreferrer">
              {data.office.label || "Visit our office"}
            </a>
          )}
        </div>
      )}
    </div>
  );
}