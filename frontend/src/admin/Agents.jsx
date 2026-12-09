import { useState } from 'react';
import { Link } from 'react-router-dom';
import { adminApi } from '../api/adminApi.js';
import { useLoader } from './hooks.js';
import PropertyDialog from './PropertyDialog.jsx';
import {
  Avatar, Badge, Card, ErrorNote, Loading, PageHead, agentContact, ago, shortAgent,
} from './ui.jsx';

const asList = (v) => [].concat(v);

export default function Agents() {
  const { data, error, loading } = useLoader(() => adminApi.agents(), [], 10000);
  const [prop, setProp] = useState(null);
  const agents = data?.agents || [];

  if (loading && !data) return <Loading />;
  return (
    <>
      <PageHead title="Agents" sub="Workload against capacity, clients, homes in use and recent assignments." />
      <ErrorNote message={error} />
      <div className="agent-grid">
        {agents.map((a) => {
          const { phone, email } = agentContact(a);
          const pct = Math.min(100, (a.active_leads / Math.max(1, a.capacity)) * 100);
          return (
            <Card key={a.id}>
              <div className="agent-line" style={{ margin: 0 }}>
                <Avatar name={a.name} size={44} />
                <div style={{ flex: 1, minWidth: 0 }}>
                  <b>{shortAgent(a.name)}</b>
                  <div className="muted small">{a.id}{a.office ? ` \u00b7 ${a.office}` : ''}</div>
                </div>
                <Badge tone={a.available === false ? 'err' : 'ok'}>{a.available === false ? 'unavailable' : 'available'}</Badge>
              </div>

              <div>
                <div className="wl-top">
                  <span className="muted small">Workload</span>
                  <b>{a.active_leads} / {a.capacity}</b>
                </div>
                <div className="meter"><i style={{ width: `${pct}%` }} /></div>
                <p className="muted small" style={{ marginTop: 4 }}>
                  {a.base_leads} existing + {a.live_leads} from this system
                </p>
              </div>

              <div className="agent-stats">
                <div><b>{a.assigned_count}</b><span>clients</span></div>
                <div><b>{a.properties_engaged.length}</b><span>homes in use</span></div>
                <div><b>{a.properties_shared_with_other_agents.length}</b><span>shared homes</span></div>
              </div>

              <div className="muted small">{phone || 'no phone'} &middot; {email || 'no email'}</div>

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

              {a.properties_engaged.length > 0 && (
                <div>
                  <p className="muted small" style={{ marginBottom: 4 }}>Homes in use</p>
                  <div className="chips-inline">
                    {a.properties_engaged.map((n) => {
                      const sharedHome = a.properties_shared_with_other_agents.includes(n);
                      return (
                        <button key={n} className={`tag ${sharedHome ? 'warn' : ''}`} style={{ border: 0, cursor: 'pointer' }}
                          onClick={() => setProp(n)} title={sharedHome ? 'Shared with another agent' : ''}>
                          {n}{sharedHome ? ' (shared)' : ''}
                        </button>
                      );
                    })}
                  </div>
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
          );
        })}
      </div>
      {prop && <PropertyDialog number={prop} onClose={() => setProp(null)} />}
    </>
  );
}