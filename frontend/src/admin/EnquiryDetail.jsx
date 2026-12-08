import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { adminApi } from '../api/adminApi.js';
import { useAdmin } from './AdminContext.jsx';
import { useLoader } from './hooks.js';
import PropertyDialog from './PropertyDialog.jsx';
import {
  Avatar, Badge, BulletList, Card, ErrorNote, KV, Loading, StatusBadge, ago, money, shortAgent, when,
} from './ui.jsx';

const MODE_LABELS = { hard: 'Hard filter', soft: 'Ranking only', none: 'Not applied' };

function AssignForm({ detail, onDone }) {
  const firstFree = detail.agents.find((a) => a.available && a.id !== detail.summary.agent_id);
  const [agentId, setAgentId] = useState(firstFree ? firstFree.id : '');
  const [reason, setReason] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function submit() {
    setBusy(true);
    setError('');
    try {
      await adminApi.assign(detail.summary.session_ref, { agent_id: agentId, reason });
      setReason('');
      onDone();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div style={{ marginTop: 10 }}>
      <div className="bar">
        <select className="select" value={agentId} onChange={(e) => setAgentId(e.target.value)} aria-label="Agent">
          {detail.agents.map((a) => (
            <option key={a.id} value={a.id} disabled={!a.available}>
              {shortAgent(a.name)} ({a.active_leads} leads{a.available ? '' : ', unavailable'})
            </option>
          ))}
        </select>
        <input className="input" maxLength={300} placeholder="Reason (optional)" value={reason}
          onChange={(e) => setReason(e.target.value)} aria-label="Reason" />
        <button className="btn primary" disabled={busy || !agentId} onClick={submit}>
          {detail.assigned_agent ? 'Reassign' : 'Assign'}
        </button>
      </div>
      <ErrorNote message={error} />
    </div>
  );
}

function FollowUpForm({ detail, onDone }) {
  const initial = !!detail.admin.followed_up_at;
  const [status, setStatus] = useState('');
  const [followed, setFollowed] = useState(initial);
  const [note, setNote] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function save() {
    setBusy(true);
    setError('');
    const body = { note };
    if (status) body.status = status;
    if (followed !== initial) body.followed_up = followed;
    try {
      await adminApi.update(detail.summary.session_ref, body);
      setNote('');
      setStatus('');
      onDone();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <div className="bar">
        <select className="select" value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Change status">
          <option value="">Keep status</option>
          <option value="recommended">Recommended</option>
          <option value="unassigned">Unassigned</option>
          <option value="closed">Close enquiry</option>
        </select>
        <label style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
          <input type="checkbox" checked={followed} onChange={(e) => setFollowed(e.target.checked)} />
          Followed up
        </label>
      </div>
      <textarea className="textarea" rows={2} maxLength={1000} value={note}
        placeholder="Internal note (never shown to the client)" onChange={(e) => setNote(e.target.value)} />
      <p style={{ marginTop: 8 }}>
        <button className="btn primary small" disabled={busy} onClick={save}>Save</button>
      </p>
      <ErrorNote message={error} />
    </>
  );
}

function CommentAnalysis({ an }) {
  if (!an) return <p className="muted">The client did not add a comment.</p>;
  return (
    <>
      <p><b>Original (verbatim)</b></p>
      <pre className="pre">{an.original_comment}</pre>
      <p style={{ marginTop: 10 }}>
        <b>Normalised</b> <Badge>{an.source === 'llm' ? `LLM ${an.model || ''}` : 'rule-based'}</Badge>
      </p>
      <pre className="pre">{an.normalized_comment}</pre>

      <div className="table-wrap" style={{ marginTop: 10 }}>
        <table>
          <thead>
            <tr><th>Extracted requirement</th><th>Strength</th><th>Status</th><th>Used as</th><th>Evidence</th><th>Note</th></tr>
          </thead>
          <tbody>
            {an.items.length === 0 && <tr><td colSpan="6" className="muted">Nothing extracted</td></tr>}
            {an.items.map((i, idx) => (
              <tr key={idx}>
                <td>{i.label} {i.conflict && <Badge tone="err">conflict</Badge>}</td>
                <td>{i.strength === 'firm' ? 'required' : 'preferred'}</td>
                <td><Badge tone={i.status === 'confirmed' ? 'ok' : 'warn'}>{i.status === 'confirmed' ? 'confirmed' : 'needs review'}</Badge></td>
                <td>{MODE_LABELS[i.mode] || i.mode}</td>
                <td className="muted">{i.evidence}</td>
                <td>{i.note}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {an.budget_flexibility && (
        <p style={{ marginTop: 10 }}>
          <b>Budget flexibility:</b> {an.budget_flexibility.level} - {an.budget_flexibility.note}{' '}
          <Badge tone={an.budget_flexibility.status === 'confirmed' ? 'ok' : 'warn'}>{an.budget_flexibility.status}</Badge>
        </p>
      )}
      {an.move_in_timeline && <p><b>Move-in timeline:</b> {an.move_in_timeline.text}</p>}
      {an.contradictions.length > 0 && (
        <>
          <p className="error-text"><b>Contradictions</b></p>
          <BulletList items={an.contradictions} render={(c) => `${c.text} - ${c.reason}`} />
        </>
      )}
      {an.needs_clarification.length > 0 && (
        <>
          <p><b>Needs clarification</b></p>
          <BulletList items={an.needs_clarification} />
        </>
      )}
      {an.unmapped.length > 0 && (
        <>
          <p><b>Other notes (not in property data)</b></p>
          <BulletList items={an.unmapped} render={(u) => `${u.text} - ${u.reason}`} />
        </>
      )}
    </>
  );
}

function HomeCard({ p, m, onOpen }) {
  return (
    <button className="home-card" onClick={() => onOpen(p.number)}>
      <div className="home-top">
        <span className="rank">#{m.rank}</span>
        <span className="muted">{p.number}</span>
        {p.is_sample_data && <Badge>sample</Badge>}
      </div>
      <div className="home-title">{p.bedrooms} BHK {p.property_type}</div>
      <div className="muted small">{p.location}</div>
      <div className="home-rent">{money(p.rent)}<small> /mo</small></div>
      <div className="chips-inline">
        {(m.highlights || []).slice(0, 2).map((h, i) => <span className="tag" key={i}>{h}</span>)}
        {(m.tradeoffs || []).length > 0 && (
          <span className="tag warn">{m.tradeoffs.length} difference{m.tradeoffs.length > 1 ? 's' : ''}</span>
        )}
      </div>
    </button>
  );
}

function SummaryTab({ d, canEdit, reload, openProperty, goAudit }) {
  const x = d.data;
  const an = (x.comment || {}).analysis;
  const answers = x.answers || [];
  const chosen = answers.filter((a) => a.criterion);
  const skipped = answers.filter((a) => !a.criterion);
  const ag = d.assigned_agent;
  const prop = d.proposed_agent;
  const flagged = an ? an.items.filter((i) => i.status !== 'confirmed').length + an.contradictions.length : 0;

  return (
    <div className="detail-grid">
      <div>
        <Card title="Looking for">
          <div className="chips-inline">
            {chosen.length === 0 && <span className="muted">No menu choices yet</span>}
            {chosen.map((a, i) => <span className="tag" key={i}><em>{a.topic}</em>{a.label}</span>)}
            {skipped.map((a, i) => <span className="tag mute" key={`s${i}`}>{a.topic}: any</span>)}
          </div>

          {x.comment?.original && (
            <div style={{ marginTop: 14 }}>
              <p className="muted small" style={{ marginBottom: 6 }}>Client comment (verbatim)</p>
              <blockquote className="quote">{x.comment.original}</blockquote>
              {an && (
                <div className="chips-inline" style={{ marginTop: 10 }}>
                  {an.items.map((i, idx) => (
                    <span key={idx} className={`tag ${i.status === 'confirmed' ? '' : 'warn'}`}>
                      {i.label}{i.strength === 'firm' ? ' \u00b7 required' : ''}
                    </span>
                  ))}
                  {an.budget_flexibility && <span className="tag warn">Budget flexibility</span>}
                  {an.move_in_timeline && <span className="tag">{an.move_in_timeline.text}</span>}
                </div>
              )}
              {flagged > 0 && (
                <p className="small" style={{ marginTop: 8 }}>
                  <Badge tone="warn">{flagged} to review</Badge>{' '}
                  <button className="btn ghost small" onClick={goAudit}>Open extraction details</button>
                </p>
              )}
            </div>
          )}
        </Card>

        <Card title={`Recommended homes (${d.matched_properties.length})`}>
          {d.matched_properties.length === 0 ? (
            <p className="muted">No homes were recommended.</p>
          ) : (
            <div className="hscroll">
              {d.matched_properties.map((p) => {
                const m = (x.matches || []).find((z) => z.property_number === p.number) || {};
                return <HomeCard key={p.number} p={p} m={m} onOpen={openProperty} />;
              })}
            </div>
          )}
        </Card>

        <Card>
          <details className="fold">
            <summary>Agent brief</summary>
            <pre className="pre">{x.brief || 'Not generated yet'}</pre>
          </details>
        </Card>
      </div>

      <div>
        <Card title="Agent">
          {ag ? (
            <div className="agent-line">
              <Avatar name={ag.name} size={40} />
              <div>
                <b>{ag.name}</b>
                <div className="muted small">{ag.phone}</div>
                <div className="muted small">{ag.email}</div>
              </div>
            </div>
          ) : (
            <p className="muted">
              Not assigned yet{prop ? `. System suggests ${shortAgent(prop.name)}.` : '.'}
            </p>
          )}
          {x.assignment_reason && <p className="muted small">{x.assignment_reason}</p>}
          {canEdit && d.can_assign && <AssignForm key={d.summary.agent_id || 'none'} detail={d} onDone={reload} />}
        </Card>

        <Card title="Follow-up and notes">
          {canEdit && <FollowUpForm key={d.admin.followed_up_at || 'none'} detail={d} onDone={reload} />}
          <BulletList items={d.admin.notes || []} render={(n) => (
            <><span className="muted">{ago(n.at)} {n.by}:</span> {n.text}</>
          )} />
        </Card>
      </div>
    </div>
  );
}

function AuditTab({ d }) {
  const x = d.data;
  const sr = x.search_report || {};
  const excluded = (sr.excluded_by_comment_filters || []).map(
    (e) => `${e.property} (failed: ${e.failed.join(', ')})`
  );
  return (
    <>
      <Card title="Menu selections">
        <div className="table-wrap">
          <table>
            <thead>
              <tr><th>#</th><th>Topic</th><th>Answer</th><th>Question by</th><th>Properties</th><th>Options shown</th><th>Excluded</th></tr>
            </thead>
            <tbody>
              {(x.answers || []).length === 0 && <tr><td colSpan="7" className="muted">No answers yet</td></tr>}
              {(x.answers || []).map((a, i) => (
                <tr key={i}>
                  <td>{i + 1}</td>
                  <td>{a.topic}</td>
                  <td>{a.criterion ? a.label : <Badge>no preference</Badge>}</td>
                  <td>{a.chosen_by}</td>
                  <td>{a.candidates_before} &rarr; {a.candidates_after}</td>
                  <td className="muted">{(a.options_shown || []).map((o) => `${o.label} (${o.count})`).join('; ')}</td>
                  <td className="muted">{(a.excluded || []).length ? a.excluded.join(', ') : '-'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Card title="Comment extraction">
        <CommentAnalysis an={(x.comment || {}).analysis} />
      </Card>

      <div className="two-col">
        <Card title="Search and filtering">
          <KV rows={[
            ['Pool', sr.pool_size],
            ['After menu selections', sr.after_menu_selections],
            ['Hard comment requirements', <BulletList items={sr.hard_comment_requirements} />],
            ['Soft comment preferences', <BulletList items={sr.soft_comment_preferences} />],
            ['After hard comment filters', sr.after_hard_comment_filters],
            ['Budget stretch ceiling', sr.stretch_ceiling ? money(sr.stretch_ceiling) : 'none'],
            ['Status', sr.status],
            ['Ranking rule', sr.ranking_rule],
            ['Excluded by comment filters', <BulletList items={excluded} />],
          ]} />
        </Card>

        <Card title="Ranking per home">
          <BulletList items={x.matches || []} render={(m) => (
            <><b>#{m.rank} {m.property_number}</b> <span className="muted">{m.why}</span></>
          )} />
        </Card>
      </div>

      <div className="two-col">
        <Card title="Assignment history">
          <div className="table-wrap">
            <table>
              <thead><tr><th>When</th><th>Type</th><th>Agent</th><th>By</th><th>Reason</th></tr></thead>
              <tbody>
                {d.history.length === 0 && <tr><td colSpan="5" className="muted">None</td></tr>}
                {d.history.map((h) => (
                  <tr key={h.id}>
                    <td>{when(h.at)}</td><td>{h.kind}</td>
                    <td>{h.previous_agent_id || '-'} &rarr; {h.agent_id}</td>
                    <td>{h.by_user}</td><td>{h.reason}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>

        <Card title="AI involvement and event log">
          <BulletList items={x.llm_log || []} render={(l) =>
            `${l.stage}: ${l.used_llm ? `LLM (${l.model})` : 'rules/fallback'} - ${l.output}`} />
          <hr style={{ border: 0, borderTop: '1px solid var(--line)', margin: '12px 0' }} />
          <BulletList items={x.events || []} render={(e) => (
            <><span className="muted">{when(e.at)}</span> {e.event} {e.detail}</>
          )} />
        </Card>
      </div>
    </>
  );
}

export default function EnquiryDetail() {
  const { ref } = useParams();
  const { user } = useAdmin();
  const canEdit = user.role === 'admin';
  const [tab, setTab] = useState('summary');
  const [propNumber, setPropNumber] = useState(null);
  const { data: d, error, loading, reload } = useLoader(() => adminApi.enquiry(ref), [ref], 5000);

  if (loading && !d) return <Loading />;
  if (!d) {
    return (
      <>
        <p><Link to="/admin/enquiries">&larr; All enquiries</Link></p>
        <ErrorNote message={error || 'Enquiry not found'} />
      </>
    );
  }

  const s = d.summary;
  const ag = d.assigned_agent;

  return (
    <>
      <p style={{ marginBottom: 12 }}><Link to="/admin/enquiries">&larr; All enquiries</Link></p>
      <ErrorNote message={error} />

      <Card>
        <div className="head-card">
          <div className="head-main">
            <Avatar name={s.customer_name} size={52} />
            <div>
              <h2>{s.customer_name}</h2>
              <div className="muted">{s.customer_phone} &middot; {s.session_ref}</div>
              <div className="head-meta">
                <StatusBadge status={s.status} />
                <Badge>{s.stage}</Badge>
                {s.needs_review && <Badge tone="warn">comment needs review</Badge>}
                <span className="muted small">Created {ago(s.created_at)} &middot; updated {ago(s.updated_at)}</span>
              </div>
            </div>
          </div>
          <div>
            {ag ? (
              <div className="agent-line" style={{ margin: 0 }}>
                <Avatar name={ag.name} />
                <div><b>{shortAgent(ag.name)}</b><div className="muted small">assigned agent</div></div>
              </div>
            ) : <span className="muted">No agent yet</span>}
          </div>
        </div>
      </Card>

      <div className="tabs" role="tablist">
        <button className={tab === 'summary' ? 'on' : ''} onClick={() => setTab('summary')}>Summary</button>
        <button className={tab === 'audit' ? 'on' : ''} onClick={() => setTab('audit')}>Audit trail</button>
      </div>

      {tab === 'summary' ? (
        <SummaryTab d={d} canEdit={canEdit} reload={reload} openProperty={setPropNumber}
          goAudit={() => setTab('audit')} />
      ) : (
        <AuditTab d={d} />
      )}

      {propNumber && <PropertyDialog number={propNumber} onClose={() => setPropNumber(null)} />}
    </>
  );
}