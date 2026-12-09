import { Link } from 'react-router-dom';

export const money = (v) => (v == null || v === '' ? '-' : `Rs.${Number(v).toLocaleString('en-IN')}`);
export const when = (v) => (v ? String(v).replace('T', ' ') : '-');

export function ago(v) {
  if (!v) return '-';
  const t = new Date(v).getTime();
  if (Number.isNaN(t)) return String(v);
  const s = Math.max(0, (Date.now() - t) / 1000);
  if (s < 60) return 'just now';
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  if (s < 86400 * 7) return `${Math.floor(s / 86400)}d ago`;
  return new Date(v).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' });
}

export const STATUS_LABELS = {
  in_progress: 'In progress',
  recommended: 'Recommended',
  pending_approval: 'Awaiting approval',
  assigned: 'Assigned',
  unassigned: 'Unassigned',
  closed: 'Closed',
};

export const STAGE_LABELS = {
  questions: 'Answering questions',
  comments: 'Adding comments',
  results: 'Viewing results',
  agent_assigned: 'Agent assigned',
  awaiting_agent: 'Awaiting agent',
  no_match: 'No match',
};

/* Falls back to a readable version of the raw stage, e.g. "some_stage" -> "Some stage" */
export function stageLabel(stage) {
  if (!stage) return '-';
  if (STAGE_LABELS[stage]) return STAGE_LABELS[stage];
  const s = String(stage).replace(/_/g, ' ');
  return s.charAt(0).toUpperCase() + s.slice(1);
}

/* Returns { phone, email } for an agent. Safe for null/undefined. */
export function agentContact(agent) {
  if (!agent) return { phone: '', email: '' };
  return {
    phone: agent.phone || agent.mobile || agent.phone_number || agent.contact || '',
    email: agent.email || '',
  };
}

/* "Agent A (Ravi Kumar)" -> "Ravi Kumar" */
export function shortAgent(name) {
  if (!name) return '';
  const m = String(name).match(/\((.+)\)/);
  return m ? m[1] : name;
}

/* "2 BHK . Apartment . Indiranagar . up to Rs.60,000" */
export function requirementText(i) {
  return [
    i.bedrooms ? `${i.bedrooms} BHK` : '',
    i.property_type,
    i.location,
    i.budget_max ? `up to ${money(i.budget_max)}` : '',
  ].filter(Boolean).join(' \u00b7 ');
}

const PAIRS = [
  ['#b5d1ec', '#1f305e'],
  ['#fadbd6', '#7a3a33'],
  ['#a4b2d6', '#1f305e'],
  ['#4b6e9c', '#ffffff'],
  ['#1f305e', '#ffffff'],
];

export function initials(name) {
  const parts = String(name || '?').replace(/\(.*?\)/g, '').trim().split(/\s+/).filter(Boolean);
  return ((parts[0] || '?')[0] + (parts.length > 1 ? parts[parts.length - 1][0] : '')).toUpperCase();
}

export function Avatar({ name, size = 36 }) {
  let h = 0;
  for (const c of String(name || '')) h = (h * 31 + c.charCodeAt(0)) >>> 0;
  const [bg, fg] = PAIRS[h % PAIRS.length];
  return (
    <span className="av" aria-hidden="true"
      style={{ width: size, height: size, background: bg, color: fg, fontSize: Math.round(size * 0.38) }}>
      {initials(name)}
    </span>
  );
}

export function Badge({ tone = '', children }) {
  return <span className={`badge ${tone}`}>{children}</span>;
}

export function StatusBadge({ status }) {
  const tone = status === 'assigned' ? 'ok' : status === 'unassigned' || status === 'pending_approval' ? 'warn' : '';
  return <Badge tone={tone}>{STATUS_LABELS[status] || status}</Badge>;
}

/* How busy a property is: free | engaged | shared | at_capacity */
export function EngagementBadge({ engagement }) {
  if (!engagement) return null;
  const tone = { free: '', engaged: 'ok', shared: 'warn', at_capacity: 'err' }[engagement.state] || '';
  return <Badge tone={tone}>{engagement.label}</Badge>;
}

export function PageHead({ title, sub, children }) {
  return (
    <div className="page-head">
      <div>
        <div className="crumb"><Link to="/admin">Haven</Link> / {title}</div>
        <h1>{title}</h1>
        {sub && <p>{sub}</p>}
      </div>
      {children && <div>{children}</div>}
    </div>
  );
}

export function Card({ title, action, children }) {
  return (
    <section className="acard">
      {title && (
        <div className="acard-head">
          <h2>{title}</h2>
          {action}
        </div>
      )}
      {children}
    </section>
  );
}

/* rows: array of [label, node] */
export function KV({ rows }) {
  return (
    <dl className="kv">
      {rows.map(([k, v]) => (
        <div key={k} style={{ display: 'contents' }}>
          <dt>{k}</dt>
          <dd>{v === undefined || v === null || v === '' ? '-' : v}</dd>
        </div>
      ))}
    </dl>
  );
}

export function BulletList({ items, render = (x) => x }) {
  if (!items || items.length === 0) return <span className="muted">none</span>;
  return (
    <ul className="plain-list">
      {items.map((x, i) => <li key={i}>{render(x)}</li>)}
    </ul>
  );
}

export function ErrorNote({ message }) {
  return message ? <p className="error-text" role="alert">{message}</p> : null;
}

export function Loading() {
  return <p className="muted">Loading...</p>;
}