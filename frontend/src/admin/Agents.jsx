import { Link } from 'react-router-dom';
import { adminApi } from '../api/adminApi.js';
import { useLoader } from './hooks.js';
import { Avatar, Badge, Card, ErrorNote, Loading, PageHead, ago, shortAgent } from './ui.jsx';

const asList = (v) => [].concat(v);

export default function Agents() {
  const { data, error, loading } = useLoader(() => adminApi.agents(), [], 10000);
  const agents = data?.items || [];
  const max = Math.max(1, ...agents.map((a) => a.active_leads));

  if (loading && !data) return <Loading />;
  return (
    <>
      <PageHead title="Agents" sub="Workload, contact details and recent assignments." />
      <ErrorNote message={error} />
      <div className="agent-grid">
        {agents.map((a) => (
          <Card key={a.id}>
            <div className="agent-line" style={{ margin: 0 }}>
              <Avatar name={a.name} size={44} />
              <div style={{ flex: 1, minWidth: 0 }}>
                <b>{shortAgent(a.name)}</b>
                <div className="muted small">{a.id} &middot; {a.office}</div>
              </div>
              <Badge tone={a.available ? 'ok' : 'err'}>{a.available ? 'available' : 'unavailable'}</Badge>
            </div>

            <div>
              <div className="wl-top"><span className="muted small">Workload</span><b>{a.active_leads}</b></div>
              <div className="meter"><i style={{ width: `${(a.active_leads / max) * 100}%` }} /></div>
            </div>

            <div className="agent-stats">
              <div><b>{a.assigned_in_system}</b><span>via system</span></div>
              <div><b>{a.properties_responsible}</b><span>properties</span></div>
              <div><b>{a.assigned_enquiries.length}</b><span>enquiries</span></div>
            </div>

            <div className="muted small">{a.phone} &middot; {a.email}</div>

            {(a.areas || a.specializations) && (
              <div className="chips-inline">
                {a.areas && asList(a.areas).map((x) => <span className="tag" key={`a${x}`}>{x}</span>)}
                {a.specializations && asList(a.specializations).map((x) => <span className="tag mute" key={`s${x}`}>{x}</span>)}
              </div>
            )}

            {a.assigned_enquiries.length > 0 && (
              <div className="chips-inline">
                {a.assigned_enquiries.map((e) => (
                  <Link key={e.session_ref} className="tag" to={`/admin/enquiries/${e.session_ref}`}>{e.customer_name}</Link>
                ))}
              </div>
            )}

            <details className="fold">
              <summary>Recent history ({a.history.length})</summary>
              {a.history.length === 0 ? <span className="muted">None</span> : (
                <ul className="plain-list small">
                  {a.history.slice(0, 8).map((h) => (
                    <li key={h.id}>
                      {ago(h.at)}: {h.kind} {h.previous_agent_id || '-'} &rarr; {h.agent_id} by {h.by_user}
                    </li>
                  ))}
                </ul>
              )}
            </details>
          </Card>
        ))}
      </div>
    </>
  );
}