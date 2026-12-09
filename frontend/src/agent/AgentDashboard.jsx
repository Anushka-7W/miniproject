import { useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { agentApi } from '../api/agentApi.js';
import { useLoader } from '../admin/hooks.js';
import {
  Avatar, Badge, Card, ErrorNote, Loading, StatusBadge, ago, requirementText, shortAgent, stageLabel,
} from '../admin/ui.jsx';

const DAY = 24 * 60 * 60 * 1000;
const isOpen = (i) => i.status !== 'closed';
const isNew = (i) => isOpen(i) && !i.followed_up && Date.now() - new Date(i.assigned_at).getTime() < DAY;

const VIEWS = {
  active: { label: 'Active', fn: isOpen },
  followup: { label: 'Follow-up due', fn: (i) => isOpen(i) && !i.followed_up },
  closed: { label: 'Closed', fn: (i) => !isOpen(i) },
  all: { label: 'All', fn: () => true },
};

export default function AgentDashboard({ agent }) {
  const [view, setView] = useState('active');
  const [q, setQ] = useState('');
  const navigate = useNavigate();
  const list = useLoader(() => agentApi.enquiries(), [], 5000);

  const items = list.data?.items || [];
  const counts = useMemo(
    () => Object.fromEntries(Object.entries(VIEWS).map(([k, v]) => [k, items.filter(v.fn).length])),
    [items]
  );
  const ql = q.trim().toLowerCase();
  const rows = items
    .filter(VIEWS[view].fn)
    .filter((i) => !ql || [i.customer_name, i.customer_phone, i.location, i.session_ref, i.comment]
      .some((x) => String(x || '').toLowerCase().includes(ql)));
  const newCount = items.filter(isNew).length;

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Hello, {shortAgent(agent.name)}</h1>
          <p>Clients assigned to you appear here automatically. This page refreshes every few seconds.</p>
        </div>
        <div>
          <input className="input" style={{ minWidth: 220 }} placeholder="Search name, phone, area, comment"
            value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search your clients" />
        </div>
      </div>

      <div className="kpi-grid">
        <div className="kpi">
          <div className="kpi-label">Active clients</div>
          <div className="kpi-row"><span className="kpi-num">{counts.active}</span></div>
        </div>
        <div className="kpi">
          <div className="kpi-label">Follow-ups due</div>
          <div className="kpi-row">
            <span className="kpi-num">{counts.followup}</span>
            {counts.followup > 0 && <span className="delta warn">needs you</span>}
          </div>
        </div>
        <div className="kpi">
          <div className="kpi-label">New in 24h</div>
          <div className="kpi-row"><span className="kpi-num">{newCount}</span></div>
        </div>
        <div className="kpi">
          <div className="kpi-label">Closed</div>
          <div className="kpi-row"><span className="kpi-num">{counts.closed}</span></div>
        </div>
      </div>

      <div className="seg" role="tablist" aria-label="Filter your clients" style={{ marginTop: 16 }}>
        {Object.entries(VIEWS).map(([k, v]) => (
          <button key={k} type="button" className={view === k ? 'on' : ''} onClick={() => setView(k)}>
            {v.label} <b>{counts[k]}</b>
          </button>
        ))}
      </div>

      <ErrorNote message={list.error} />
      <Card>
        {list.loading && !list.data ? <Loading /> : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Client</th>
                  <th>Looking for</th>
                  <th>Status</th>
                  <th className="hide-sm">Assigned</th>
                  <th className="hide-sm">Follow-up</th>
                  <th className="hide-sm">Updated</th>
                </tr>
              </thead>
              <tbody>
                {rows.length === 0 && (
                  <tr>
                    <td colSpan="6" className="muted">
                      {items.length === 0
                        ? 'No clients assigned to you yet. New enquiries appear here the moment they are assigned.'
                        : 'No clients in this view'}
                    </td>
                  </tr>
                )}
                {rows.map((i) => (
                  <tr key={i.session_ref} className="click" title={i.session_ref}
                    onClick={() => navigate(`/admin/agent/enquiries/${i.session_ref}`)}>
                    <td>
                      <div className="cell-client">
                        <Avatar name={i.customer_name} />
                        <div>
                          <b>{i.customer_name}</b>
                          <span>{i.customer_phone}</span>
                        </div>
                      </div>
                    </td>
                    <td>
                      {requirementText(i) || <span className="muted">Still choosing</span>}
                      <span className="sub">
                        {i.recommended.length} home{i.recommended.length === 1 ? '' : 's'} recommended
                        {i.comment && <span title={i.comment}> &middot; &#128172; comment</span>}
                      </span>
                    </td>
                    <td>
                      <StatusBadge status={i.status} />
                      <span className="sub">{stageLabel(i.stage)}</span>
                    </td>
                    <td className="hide-sm">
                      {ago(i.assigned_at)}
                      <span className="sub">
                        {i.assigned_kind === 'auto' ? 'Auto-assigned' : i.assigned_kind ? 'Assigned by admin' : ''}
                      </span>
                    </td>
                    <td className="hide-sm">
                      {!isOpen(i) ? <span className="muted">-</span>
                        : i.followed_up ? <Badge tone="ok">Done</Badge>
                          : <Badge tone="warn">{isNew(i) ? 'New' : 'Due'}</Badge>}
                    </td>
                    <td className="hide-sm muted">{ago(i.updated_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </>
  );
}