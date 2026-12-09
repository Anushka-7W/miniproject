import { useEffect, useState } from 'react';
import { clientApi } from '../api/clientApi.js';

/* Shows the result of the hand-over to the team. Polls the backend so that an admin
   (re)assigning an agent shows up here without the client doing anything. */
export default function AckCard({ name, token, initial }) {
  const [a, setA] = useState(initial || null);

  useEffect(() => {
    if (!token) return undefined;
    let alive = true;
    const load = async () => {
      try {
        const r = await clientApi.assignment(token);
        if (alive) setA(r);
      } catch {
        /* keep showing the last known result */
      }
    };
    const every = Math.max(5000, (initial && initial.poll_after_ms) || 15000);
    const id = setInterval(load, every);
    return () => {
      alive = false;
      clearInterval(id);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token]);

  const first = (name || '').trim().split(/\s+/)[0] || 'there';
  const agent = a && a.outcome === 'agent_assigned' ? a.agent : null;
  const unmatched = a && a.matched === false;

  let title = 'Your details have been shared with our team';
  let body = `Thank you, ${first}. An agent will be assigned to you and will be in touch shortly.`;
  if (agent && unmatched) {
    title = 'Would you like to connect with our team? We have set that up';
    body = `${agent.name} has been assigned to help you find the right home.`;
  } else if (agent) {
    title = 'Agent assigned';
    body = `${agent.name} will contact you soon.`;
  } else if (unmatched) {
    title = 'We are lining up someone from our team';
    body = 'Your requirements are saved. An agent will be assigned to you shortly.';
  }

  return (
    <section className="ack" role="status" aria-live="polite">
      <div className="ack-head">
        <span className="ack-tick" aria-hidden="true">&#10003;</span>
        <div>
          <h3>{title}</h3>
          <p>{body}</p>
        </div>
      </div>

      {agent && (
        <div style={{ marginTop: 12, display: 'grid', gap: 4, fontSize: 15 }}>
          <div><strong>Your agent:</strong> {agent.name}</div>
          {agent.phone && (
            <div><strong>Phone:</strong> <a href={`tel:${String(agent.phone).replace(/\s+/g, '')}`}>{agent.phone}</a></div>
          )}
          {agent.email && (
            <div><strong>Email:</strong> <a href={`mailto:${agent.email}`}>{agent.email}</a></div>
          )}
        </div>
      )}

      {a && a.next_steps && <p style={{ marginTop: 10, fontSize: 15 }}>{a.next_steps}</p>}

      {a && a.office && a.office.map_url && (
        <p style={{ marginTop: 10 }}>
          <a href={a.office.map_url} target="_blank" rel="noopener noreferrer">
            {a.office.label || 'Visit our office'}
          </a>
        </p>
      )}

      <ol className="ack-steps" style={{ gridTemplateColumns: 'repeat(2, 1fr)' }}>
        <li className="done"><span>1</span>Requirements received</li>
        <li className={agent ? 'done' : ''}><span>2</span>Agent assigned</li>
      </ol>
    </section>
  );
}