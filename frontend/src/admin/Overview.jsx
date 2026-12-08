import { Link } from 'react-router-dom';
import { adminApi } from '../api/adminApi.js';
import { useAdmin } from './AdminContext.jsx';
import { Donut, StackBar, Trend } from './charts.jsx';
import { useLoader } from './hooks.js';
import {
  Avatar, Card, ErrorNote, Loading, PageHead, StatusBadge, ago, requirementText, shortAgent,
} from './ui.jsx';

/* Pipeline goes light to dark as an enquiry progresses; blush marks the stuck ones. */
const PIPELINE = [
  ['in_progress', 'In progress', '#b5d1ec'],
  ['recommended', 'Recommended', '#a4b2d6'],
  ['pending_approval', 'Awaiting approval', '#4b6e9c'],
  ['assigned', 'Assigned', '#1f305e'],
  ['unassigned', 'Unassigned', '#f1b3aa'],
  ['closed', 'Closed', '#dfe5f1'],
];

const ICONS = {
  inbox: <path d="M4 5h16v11H8l-4 4zM8 9h8M8 12h5" />,
  people: <path d="M12 12a4 4 0 100-8 4 4 0 000 8zM4 21c0-4 4-6 8-6s8 2 8 6" />,
  home: <path d="M3 11l9-8 9 8M5 10v11h14V10M10 21v-6h4v6" />,
  clock: <path d="M12 7v5l3 2M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />,
};

function KpiIcon({ name, warm }) {
  return (
    <span className={`kpi-ico ${warm ? 'warm' : ''}`} aria-hidden="true">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
        {ICONS[name]}
      </svg>
    </span>
  );
}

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
  const agents = ag.data?.items || [];
  const nameOf = (id) => shortAgent((agents.find((a) => a.id === id) || {}).name) || id;
  const maxLeads = Math.max(1, ...agents.map((a) => a.active_leads));
  const week = lastSevenDays(items);
  const weekTotal = week.reduce((n, d) => n + d.value, 0);

  const attention = o ? [
    { label: 'Waiting for an agent', n: o.unassigned_enquiries, view: 'needs_agent' },
    { label: 'Follow-ups due', n: o.awaiting_follow_up, view: 'followup' },
    { label: 'Comments to review', n: o.enquiries_needing_comment_review, view: 'review' },
  ] : [];
  const allClear = attention.every((a) => a.n === 0);

  return (
    <>
      <ErrorNote message={ov.error || enq.error} />

      {o && (
        <>
          <section className="ov-hero">
            <div>
              <h2>{greeting()}, {user.username}</h2>
              <p>
                {o.unassigned_enquiries > 0
                  ? `${o.unassigned_enquiries} enquir${o.unassigned_enquiries === 1 ? 'y is' : 'ies are'} waiting for an agent. ${o.new_enquiries_24h} new in the last 24 hours.`
                  : `Every enquiry has an agent. ${o.new_enquiries_24h} new in the last 24 hours.`}
              </p>
              <Link className="btn" to="/admin/enquiries?view=needs_agent">Review enquiries</Link>
            </div>
            <div>
              <div className="trend-title"><span>Enquiries, last 7 days</span><b>{weekTotal} total</b></div>
              <Trend data={week} />
            </div>
          </section>

          <div className="kpi-grid">
            <div className="kpi">
              <KpiIcon name="inbox" />
              <div>
                <div className="kpi-label">Total enquiries</div>
                <div className="kpi-num">{o.total_enquiries}</div>
                <div className="kpi-note">{o.new_enquiries_24h} today</div>
              </div>
            </div>
            <div className="kpi">
              <KpiIcon name="people" />
              <div>
                <div className="kpi-label">Active clients</div>
                <div className="kpi-num">{o.active_clients}</div>
                <div className="kpi-note">{o.completed_sessions} completed</div>
              </div>
            </div>
            <div className="kpi">
              <KpiIcon name="home" />
              <div>
                <div className="kpi-label">Available homes</div>
                <div className="kpi-num">{o.available_properties}<small> of {o.total_properties}</small></div>
                <div className="kpi-note">{o.shortlisted_properties} shortlisted</div>
              </div>
            </div>
            <div className="kpi">
              <KpiIcon name="clock" warm={o.unassigned_enquiries > 0} />
              <div>
                <div className="kpi-label">Agents with clients</div>
                <div className="kpi-num">{o.agents_with_clients}<small> of {o.total_agents}</small></div>
                <div className={`kpi-note ${o.unassigned_enquiries > 0 ? 'warn' : ''}`}>{o.unassigned_enquiries} unassigned</div>
              </div>
            </div>
          </div>

          <div className="ov-grid cols-3">
            <Card title="Needs attention">
              {allClear ? (
                <p className="muted">All caught up. Nothing needs you right now.</p>
              ) : (
                <div className="attn">
                  {attention.map((a) => (
                    <Link key={a.view} to={`/admin/enquiries?view=${a.view}`} className={a.n > 0 ? 'hot' : ''}>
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

            <Card title="Inventory">
              <div className="donut-wrap">
                <Donut value={o.available_properties} total={o.total_properties} label="available" />
                <div>
                  <p><b>{o.available_properties}</b> available</p>
                  <p className="muted small">{o.total_properties - o.available_properties} soon or occupied</p>
                  <p className="muted small">{o.shortlisted_properties} currently shortlisted</p>
                </div>
              </div>
            </Card>
          </div>

          <div className="ov-grid wide">
            <Card title="Recent enquiries" action={<Link to="/admin/enquiries">View all</Link>}>
              <div className="act-grid" style={{ gridTemplateColumns: '1fr' }}>
                {items.length === 0 && <span className="muted">No enquiries yet</span>}
                {items.slice(0, 6).map((i) => (
                  <Link key={i.session_ref} className="act" to={`/admin/enquiries/${i.session_ref}`}>
                    <Avatar name={i.customer_name} size={36} />
                    <div className="act-main">
                      <b>{i.customer_name}</b>
                      <span>
                        {requirementText(i) || 'Still choosing'}
                        {' | '}
                        {i.agent_id ? nameOf(i.agent_id) : i.proposed_agent ? `suggested ${nameOf(i.proposed_agent)}` : 'no agent yet'}
                      </span>
                    </div>
                    <StatusBadge status={i.status} />
                    <span className="act-time hide-sm">{ago(i.updated_at)}</span>
                  </Link>
                ))}
              </div>
            </Card>

            <Card title="Agent workload" action={<Link to="/admin/agents">All agents</Link>}>
              <div className="wl">
                {agents.length === 0 && <span className="muted">No agents</span>}
                {agents.map((a) => (
                  <div className="wl-row" key={a.id}>
                    <div className="wl-top"><span>{shortAgent(a.name)}</span><b>{a.active_leads}</b></div>
                    <div className="meter"><i style={{ width: `${(a.active_leads / maxLeads) * 100}%` }} /></div>
                  </div>
                ))}
              </div>
            </Card>
          </div>
        </>
      )}
    </>
  );
}