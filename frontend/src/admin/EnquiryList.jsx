import { useMemo, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { adminApi } from '../api/adminApi.js';
import { useDebounced, useLoader } from './hooks.js';
import {
  Avatar, Badge, Card, ErrorNote, Loading, PageHead, StatusBadge, ago, requirementText, shortAgent, stageLabel,
} from './ui.jsx';

const VIEWS = {
  all: { label: 'All', fn: () => true },
  needs_agent: { label: 'Needs agent', fn: (i) => ['unassigned', 'recommended', 'pending_approval'].includes(i.status) },
  assigned: { label: 'Assigned', fn: (i) => i.status === 'assigned' },
  followup: { label: 'Follow-up due', fn: (i) => i.status === 'assigned' && !i.followed_up },
  review: { label: 'Comment review', fn: (i) => i.needs_review },
  progress: { label: 'In progress', fn: (i) => i.status === 'in_progress' },
  closed: { label: 'Closed', fn: (i) => i.status === 'closed' },
};

export default function EnquiryList() {
  const [q, setQ] = useState('');
  const [params, setParams] = useSearchParams();
  const view = VIEWS[params.get('view')] ? params.get('view') : 'all';
  const dq = useDebounced(q);
  const navigate = useNavigate();

  const list = useLoader(() => adminApi.enquiries({ q: dq.trim() }), [dq], 5000);

  const items = list.data?.items || [];
  const counts = useMemo(
    () => Object.fromEntries(Object.entries(VIEWS).map(([k, v]) => [k, items.filter(v.fn).length])),
    [items]
  );
  const rows = items.filter(VIEWS[view].fn);

  return (
    <>
      <PageHead title="Enquiries" sub="Agents are assigned automatically. Click a row for the summary and to reassign.">
        <input className="input" style={{ minWidth: 220 }} placeholder="Search name, phone, area, comment, agent"
          value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search enquiries" />
      </PageHead>

      <div className="seg" role="tablist" aria-label="Filter enquiries">
        {Object.entries(VIEWS).map(([k, v]) => (
          <button key={k} className={view === k ? 'on' : ''} onClick={() => setParams(k === 'all' ? {} : { view: k })}>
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
                  <th className="hide-sm">Agent</th>
                  <th className="hide-sm">Homes</th>
                  <th className="hide-sm">Updated</th>
                </tr>
              </thead>
              <tbody>
                {rows.length === 0 && <tr><td colSpan="6" className="muted">No enquiries in this view</td></tr>}
                {rows.map((i) => (
                  <tr key={i.session_ref} className="click" title={i.session_ref}
                    onClick={() => navigate(`/admin/enquiries/${i.session_ref}`)}>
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
                        {i.questions_asked} question{i.questions_asked === 1 ? '' : 's'}
                        {i.comment && <span title={i.comment}> &middot; &#128172; comment </span>}
                        {i.needs_review && <Badge tone="warn">review</Badge>}
                      </span>
                    </td>
                    <td>
                      <StatusBadge status={i.status} />
                      <span className="sub">{stageLabel(i.stage)}</span>
                    </td>
                    <td className="hide-sm">
                      {i.agent_name ? shortAgent(i.agent_name) : <span className="muted">-</span>}
                    </td>
                    <td className="hide-sm">
                      {i.recommended.length === 0 ? <span className="muted">-</span>
                        : <span className="muted">{i.recommended.join(', ')}</span>}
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