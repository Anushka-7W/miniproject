import { Link } from 'react-router-dom';
import { adminApi } from '../api/adminApi.js';
import { useAdmin } from './AdminContext.jsx';
import { Trend, Donut, StackBar } from './charts.jsx';
import { useLoader } from './hooks.js';
import {
  Avatar, Card, ErrorNote, Loading, PageHead, StatusBadge, ago, requirementText, shortAgent,
} from './ui.jsx';

const PIPELINE = [
  ['in_progress', 'In progress', '#b5d1ec'],
  ['assigned', 'Assigned', '#1f305e'],
  ['unassigned', 'Needs agent', '#e3a39a'],
  ['closed', 'Closed', '#cdd4e4'],
];

function greeting() {
  const h = new Date().getHours();
  return h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening';
}

function lastSevenDays(items) {
  const out = [];
  for (let k = 6; k >= 0; k -= 1) {
    const d = new Date();
    d.setDate(d.getDate() - k);
    const key = d.toDateString();
    out.push({
      label: d.toLocaleDateString('en-IN', { weekday: 'short' }),
      value: items.filter((i) => new Date(i.created_at).toDateString() === key).length,
    });
  }
  return out;
}

export default function Overview() {
  const { user } = useAdmin();
  const ov = useLoader(() => adminApi.overview(), [], 5000);
  const enq = useLoader(() => adminApi.enquiries({}), [], 5000);
  const ag = useLoader(() => adminApi.agents(), [], 10000);

  if (ov.loading && !ov.data) return <Loading />;
  const o = ov.data;
  const items = enq.data?.items || [];
  const agents = ag.data?.agents || [];

  const attention = o ? [
    { label: 'Enquiries that need an agent', n: o.unassigned_enquiries, to: '/admin/enquiries?view=needs_agent' },
    { label: 'Follow-ups due', n: o.awaiting_follow_up, to: '/admin/enquiries?view=followup' },
    { label: 'Comments to review', n: o.needs_review, to: '/admin/enquiries?view=review' },
    { label: 'Homes shared by 2+ agents', n: o.properties_shared_by_multiple_agents, to: '/admin/properties?engagement=shared' },
  ] : [];
  const allClear = attention.every((a) => a.n === 0);

  return (
    <>
      <PageHead title="Overview" sub="A live snapshot of enquiries, agents and inventory. Refreshes every few seconds." />
      <ErrorNote message={ov.error || enq.error} />

      {o && (
        <>
          <section className="ov-hero">
            <div>
              <h2>{greeting()}, {user.username}</h2>
              <p>
                Agents are assigned automatically.{' '}
                {o.unassigned_enquiries > 0
                  ? `${o.unassigned_enquiries} enquir${o.unassigned_enquiries === 1 ? 'y needs' : 'ies need'} a manual look (no match or no agent free).`
                  : 'Nothing is waiting for an agent.'}
              </p>
              <div className="hero-pills">
                <span>{o.new_enquiries_24h} new in 24h</span>
                <span>{o.active_clients} active clients</span>
                <span>{o.available_properties} homes available</span>
              </div>
            </div>
            <Link className="btn" to="/admin/enquiries">Review enquiries &rarr;</Link>
          </section>

          <div className="kpi-grid">
            <div className="kpi">
              <div className="kpi-label">Total enquiries</div>
              <div className="kpi-row">
                <span className="kpi-num">{o.total_enquiries}</span>
                <span className="delta">+{o.new_enquiries_24h} today</span>
              </div>
            </div>
            <div className="kpi">
              <div className="kpi-label">Active clients</div>
              <div className="kpi-row">
                <span className="kpi-num">{o.active_clients}</span>
                <span className="delta">{o.completed_sessions} completed</span>
              </div>
            </div>
            <div className="kpi">
              <div className="kpi-label">Homes in use</div>
              <div className="kpi-row">
                <span className="kpi-num">{o.shortlisted_properties}<small> / {o.available_properties}</small></span>
                <span className={`delta ${o.properties_shared_by_multiple_agents > 0 ? 'warn' : ''}`}>
                  {o.properties_shared_by_multiple_agents} shared
                </span>
              </div>
            </div>
            <div className="kpi">
              <div className="kpi-label">Agents with clients</div>
              <div className="kpi-row">
                <span className="kpi-num">{o.agents_with_clients}<small> / {o.total_agents}</small></span>
                <span className={`delta ${o.unassigned_enquiries > 0 ? 'warn' : ''}`}>
                  {o.unassigned_enquiries} unassigned
                </span>
              </div>
            </div>
          </div>

          <div className="ov-grid cols-3">
            <Card title="Enquiries, last 7 days">
              <Trend data={lastSevenDays(items)} color="#1f305e" />
            </Card>

            <Card title="Needs attention">
              {allClear ? (
                <p className="muted">All caught up. Nothing needs your attention right now.</p>
              ) : (
                <div className="attn">
                  {attention.map((a) => (
                    <Link key={a.label} to={a.to} className={a.n > 0 ? 'hot' : ''}>
                      <span className="dot" />
                      {a.label}
                      <span className="n">{a.n}</span>
                    </Link>
                  ))}
                </div>
              )}
            </Card>

            <Card title="Pipeline">
              <StackBar segments={PIPELINE.map(([key, label, color]) => ({
                label, color, value: items.filter((i) => i.status === key).length,
              }))} />
            </Card>
          </div>

          <div className="ov-grid cols-3">
            <Card title="Inventory">
              <div className="donut-wrap">
                <Donut value={o.available_properties} total={o.total_properties} label="available" />
                <div>
                  <p><b>{o.available_properties}</b> available</p>
                  <p className="muted small">{o.total_properties - o.available_properties} soon or occupied</p>
                  <p className="muted small">{o.shortlisted_properties} currently in use by an agent</p>
                </div>
              </div>
            </Card>

            <Card title="Agent workload" action={<Link to="/admin/agents">All agents</Link>}>
              <div className="wl">
                {agents.length === 0 && <span className="muted">No agents</span>}
                {agents.map((a) => (
                  <div className="wl-row" key={a.id}>
                    <div className="wl-top">
                      <span>{shortAgent(a.name)}{a.available === false ? ' (unavailable)' : ''}</span>
                      <b>{a.active_leads} / {a.capacity}</b>
                    </div>
                    <div className="meter">
                      <i style={{ width: `${Math.min(100, (a.active_leads / Math.max(1, a.capacity)) * 100)}%` }} />
                    </div>
                  </div>
                ))}
              </div>
            </Card>

            <Card title="Recent activity" action={<Link to="/admin/enquiries">View all</Link>}>
              <div className="act-grid" style={{ gridTemplateColumns: '1fr' }}>
                {items.length === 0 && <span className="muted">No enquiries yet</span>}
                {items.slice(0, 5).map((i) => (
                  <Link key={i.session_ref} className="act" to={`/admin/enquiries/${i.session_ref}`}>
                    <Avatar name={i.customer_name} size={34} />
                    <div className="act-main">
                      <b>{i.customer_name}</b>
                      <span>{requirementText(i) || 'Still choosing'}</span>
                    </div>
                    <span className="act-time">{ago(i.updated_at)}</span>
                  </Link>
                ))}
              </div>
            </Card>
          </div>

          <Card title="Latest enquiries and who has them">
            <div className="act-grid">
              {items.slice(0, 8).map((i) => (
                <Link key={i.session_ref} className="act" to={`/admin/enquiries/${i.session_ref}`}>
                  <Avatar name={i.customer_name} size={34} />
                  <div className="act-main">
                    <b>{i.customer_name}</b>
                    <span>{i.agent_name ? `with ${shortAgent(i.agent_name)}` : 'no agent yet'}</span>
                  </div>
                  <StatusBadge status={i.status} />
                </Link>
              ))}
              {items.length === 0 && <span className="muted">Nothing here yet</span>}
            </div>
          </Card>
        </>
      )}
    </>
  );
}