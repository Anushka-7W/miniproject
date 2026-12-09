import { useEffect } from 'react';
import { Link } from 'react-router-dom';
import { adminApi } from '../api/adminApi.js';
import { useLoader } from './hooks.js';
import { Badge, EngagementBadge, ErrorNote, KV, Loading, StatusBadge, money, shortAgent, when } from './ui.jsx';

const SKIP = new Set(['engagement', 'amenities', 'extras', 'recommended_in', 'responsible_agent_name']);

const fmt = (k, v) => {
  if (v === null || v === undefined || v === '') return '-';
  if (typeof v === 'boolean') return v ? 'Yes' : 'No';
  if (['rent', 'deposit'].includes(k)) return money(v);
  return String(v);
};

export default function PropertyDialog({ number, onClose }) {
  const { data: x, error, loading } = useLoader(() => adminApi.property(number), [number], 10000);

  useEffect(() => {
    const onKey = (e) => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  const eg = x?.engagement;
  const rows = x
    ? [
        ...Object.entries(x).filter(([k]) => !SKIP.has(k)).map(([k, v]) => [k.replace(/_/g, ' '), fmt(k, v)]),
        ['listed agent', shortAgent(x.responsible_agent_name) || '-'],
      ]
    : [];

  return (
    <div className="modal-back" onClick={onClose} role="presentation">
      <div className="modal" role="dialog" aria-modal="true" aria-label={`Property ${number}`}
        onClick={(e) => e.stopPropagation()}>
        <div className="acard-head">
          <h2>{number}{x ? ` - ${x.location}` : ''}</h2>
          <button className="btn small" onClick={onClose}>Close</button>
        </div>

        {loading && !x && <Loading />}
        <ErrorNote message={error} />

        {x && (
          <>
            <p style={{ marginBottom: 8 }}>
              <Badge tone={x.availability === 'Available' ? 'ok' : 'warn'}>{x.availability}</Badge>{' '}
              <EngagementBadge engagement={eg} />
            </p>

            {eg.claims.length > 0 && (
              <div className="table-wrap" style={{ marginBottom: 12 }}>
                <table>
                  <thead><tr><th>Enquiry</th><th>Agent</th><th>Since</th></tr></thead>
                  <tbody>
                    {eg.claims.map((c) => (
                      <tr key={c.session_ref}>
                        <td><Link to={`/admin/enquiries/${c.session_ref}`} onClick={onClose}>{c.session_ref}</Link></td>
                        <td>{shortAgent(c.agent_name)}</td>
                        <td>{when(c.since)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {(eg.state === 'shared' || eg.state === 'at_capacity') && (
              <p className="small" style={{ marginBottom: 12 }}>
                <Badge tone="warn">Heads up</Badge>{' '}
                {eg.state === 'shared'
                  ? 'More than one agent is working this home. Coordinate viewings and offers.'
                  : 'This home has reached the active-enquiry limit. New enquiries are steered to other homes.'}
              </p>
            )}

            <KV rows={rows} />

            <h3 style={{ margin: '14px 0 6px', fontSize: 15 }}>Amenities</h3>
            <div className="chips-inline">
              {(x.amenities || []).length === 0 ? <span className="muted">none</span>
                : x.amenities.map((a) => <span className="tag" key={a}>{a}</span>)}
            </div>

            {Object.keys(x.extras || {}).length > 0 && (
              <>
                <h3 style={{ margin: '14px 0 6px', fontSize: 15 }}>Other columns</h3>
                <KV rows={Object.entries(x.extras).map(([k, v]) => [k, v])} />
              </>
            )}

            <h3 style={{ margin: '14px 0 6px', fontSize: 15 }}>Recommended in</h3>
            {x.recommended_in.length === 0 ? <p className="muted">Not recommended yet.</p> : (
              <ul className="plain-list">
                {x.recommended_in.map((e) => (
                  <li key={e.session_ref}>
                    <Link to={`/admin/enquiries/${e.session_ref}`} onClick={onClose}>{e.session_ref}</Link>{' '}
                    - {e.customer_name} <StatusBadge status={e.status} />{e.agent_id ? ` (${e.agent_id})` : ''}
                  </li>
                ))}
              </ul>
            )}
          </>
        )}
      </div>
    </div>
  );
}