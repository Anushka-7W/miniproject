import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { adminApi } from '../api/adminApi.js';
import { useAdmin } from './AdminContext.jsx';
import { useLoader } from './hooks.js';
import PropertyDialog from './PropertyDialog.jsx';
import {
  Avatar, Badge, BulletList, Card, EngagementBadge, ErrorNote, KV, Loading, StatusBadge,
  agentContact, ago, money, shortAgent, stageLabel, when,
} from './ui.jsx';

const MODE_LABELS = { hard: 'Hard filter', soft: 'Ranking only', none: 'Not applied' };
const ANSWER_MODE = { filter: 'narrows list', preference: 'ranks homes', profile: 'for the agent' };

function AssignForm({ detail, agents, onDone }) {
  const current = detail.summary.agent_id;
  const firstFree = agents.find((a) => a.available !== false && a.id !== current);
  const [agentId, setAgentId] = useState(firstFree ? firstFree.id : '');
  const [reason, setReason] = useState('');
  const [msg, setMsg] = useState(null);
  const [busy, setBusy] = useState(false);

  async function submit() {
    setBusy(true);
    setMsg(null);
    try {
      const res = await adminApi.assign(detail.summary.session_ref, { agent_id: agentId, reason });
      setReason('');
      setMsg({
        bad: !!res.warning,
        text: res.unchanged
          ? 'That agent is already assigned.'
          : res.warning || 'Agent assigned. The client portal will show them within about 15 seconds.',
      });
      onDone();
    } catch (e) {
      setMsg({ bad: true, text: e.message });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div style={{ marginTop: 10 }}>
      <div className="bar">
        <select className="select" value={agentId} onChange={(e) => setAgentId(e.target.value)} aria-label="Agent">
          {agents.map((a) => (
            <option key={a.id} value={a.id} disabled={a.available === false}>
              {shortAgent(a.name)} ({a.active_leads}/{a.capacity}{a.available === false ? ', unavailable' : ''})
            </option>
          ))}
        </select>
        <input className="input" maxLength={300} placeholder="Reason (optional)" value={reason}
          onChange={(e) => setReason(e.target.value)} aria-label="Reason" />
        <button className="btn primary" disabled={busy || !agentId} onClick={submit}>
          {current ? 'Reassign' : 'Assign'}
        </button>
      </div>
      {msg && <p className={msg.bad ? 'error-text' : 'muted small'}>{msg.text}</p>}
    </div>
  );
}

function ManageForm({ detail, onDone }) {
  const ref = detail.summary.session_ref;
  const status = detail.summary.status;
  const [note, setNote] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const adm = detail.admin || {};

  async function doit(fn) {
    setBusy(true);
    setError('');
    try {
      await fn();
      onDone();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  const followUp = () => doit(async () => { await adminApi.followUp(ref, note); setNote(''); });
  const change = (s, question) => {
    if (question && !window.confirm(question)) return;
    return doit(() => adminApi.setStatus(ref, s));
  };

  return (
    <>
      {adm.followed_up_at && (
        <p className="muted small" style={{ marginBottom: 8 }}>
          Followed up {ago(adm.followed_up_at)} by {adm.followed_up_by}
          {adm.follow_up_note ? `: ${adm.follow_up_note}` : ''}
        </p>
      )}
      <textarea className="textarea" rows={2} maxLength={500} value={note}
        placeholder="Follow-up note (internal, never shown to the client)" onChange={(e) => setNote(e.target.value)} />
      <div className="bar" style={{ marginTop: 8 }}>
        <button className="btn primary small" disabled={busy} onClick={followUp}>Mark followed up</button>
        {status === 'closed' ? (
          <button className="btn small" disabled={busy} onClick={() => change('reopen')}>Reopen</button>
        ) : (
          <>
            {detail.summary.agent_id && (
              <button className="btn small" disabled={busy}
                onClick={() => change('unassigned', 'Remove the agent from this enquiry and release its homes?')}>
                Unassign
              </button>
            )}
            <button className="btn small" disabled={busy}
              onClick={() => change('closed', 'Close this enquiry and release its homes?')}>
              Close enquiry
            </button>
          </>
        )}
      </div>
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

function HomeCard({ m, onOpen }) {
  const p = m.property;
  if (!p) return null;
  const others = m.other_enquiries || [];
  const names = [...new Set(others.map((o) => shortAgent(o.agent_name)))];
  return (
    <button className="home-card" onClick={() => onOpen(p.number)}>
      <div className="home-top">
        <span className="rank">#{m.rank}</span>
        <span className="muted">{p.number}</span>
      </div>
      <div className="home-title">{p.bedrooms} BHK {p.property_type}</div>
      <div className="muted small">{p.location}</div>
      <div className="home-rent">{money(p.rent)}<small> /mo</small></div>
      <EngagementBadge engagement={p.engagement} />
      {m.shared_with_other_agent && (
        <span className="tag warn">Also with {names.join(', ')}</span>
      )}
      <div className="chips-inline">
        {(m.highlights || []).slice(0, 2).map((h, i) => <span className="tag" key={i}>{h}</span>)}
        {(m.tradeoffs || []).length > 0 && (
          <span className="tag warn">{m.tradeoffs.length} difference{m.tradeoffs.length > 1 ? 's' : ''}</span>
        )}
      </div>
    </button>
  );
}

function portalText(s, ag) {
  if (s.status === 'assigned') return `Client sees: "Agent assigned" with ${shortAgent(ag?.name) || 'the agent'}'s name, contact details and the office link.`;
  if (s.outcome === 'not_found') return 'Client sees: the sorry message with alternative homes. Assign an agent to change this.';
  if (s.outcome === 'pending' || s.stage === 'awaiting_agent') return 'Client sees: "an agent will be assigned shortly".';
  if (s.status === 'in_progress') return 'Client has not finished the questions yet.';
  return 'No agent is attached, so the client sees no agent details.';
}

function SummaryTab({ d, agents, canEdit, reload, openProperty, goAudit }) {
  const x = d.record;
  const s = d.summary;
  const an = (x.comment || {}).analysis;
  const answers = x.answers || [];
  const chosen = answers.filter((a) => a.criterion && (a.mode || 'filter') === 'filter');
  const skipped = answers.filter((a) => a.label === 'No preference');
  const ag = d.assigned_agent;
  const contact = agentContact(ag);
  const flagged = an ? an.items.filter((i) => i.status !== 'confirmed').length + an.contradictions.length : 0;
  const last = d.history[0];

  return (
    <div className="detail-grid">
      <div>
        <Card title="Looking for">
          <div className="chips-inline">
            {chosen.length === 0 && <span className="muted">No menu choices yet</span>}
            {chosen.map((a, i) => <span className="tag" key={i}><em>{a.topic}</em>{a.label}</span>)}
            {skipped.map((a, i) => <span className="tag mute" key={`s${i}`}>{a.topic}: any</span>)}
          </div>

          {(s.preference_answers.length > 0 || s.profile_answers.length > 0) && (
            <div style={{ marginTop: 12 }}>
              {s.preference_answers.length > 0 && (
                <p className="small"><span className="muted">Ranking preferences: </span>
                  {s.preference_answers.map((t, i) => <span className="tag" key={i} style={{ marginRight: 4 }}>{t}</span>)}</p>
              )}
              {s.profile_answers.length > 0 && (
                <p className="small" style={{ marginTop: 6 }}><span className="muted">About the client: </span>
                  {s.profile_answers.map((t, i) => <span className="tag mute" key={i} style={{ marginRight: 4 }}>{t}</span>)}</p>
              )}
            </div>
          )}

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

        <Card title={`Recommended homes (${d.matches.length})`}>
          {d.matches.length === 0 ? (
            <p className="muted">No homes were recommended.</p>
          ) : (
            <div className="hscroll">
              {d.matches.map((m) => <HomeCard key={m.property_number} m={m} onOpen={openProperty} />)}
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
                <div className="muted small">{contact.phone}</div>
                <div className="muted small">{contact.email}</div>
              </div>
            </div>
          ) : (
            <p className="muted">No agent assigned.</p>
          )}
          {last && (
            <p className="muted small">
              {last.kind === 'auto' ? 'Assigned automatically' : `Assigned by ${last.by_user}`} {ago(last.at)}.
            </p>
          )}
          {x.assignment_reason && <p className="muted small">{x.assignment_reason}</p>}
          <p className="small" style={{ marginTop: 8 }}>{portalText(s, ag)}</p>
          {canEdit && agents.length > 0 && (
            <AssignForm key={`${s.agent_id || 'none'}-${agents.length}`} detail={d} agents={agents} onDone={reload} />
          )}
        </Card>

        {canEdit && (
          <Card title="Follow-up and status">
            <ManageForm key={d.admin.followed_up_at || 'none'} detail={d} onDone={reload} />
          </Card>
        )}
      </div>
    </div>
  );
}

function AuditTab({ d }) {
  const x = d.record;
  const sr = x.search_report || {};
  const excluded = (sr.excluded_by_comment_filters || []).map(
    (e) => `${e.property} (failed: ${e.failed.join(', ')})`
  );
  const shared = Object.entries(sr.shared_properties || {}).map(
    ([n, cl]) => `${n}: also with ${[...new Set(cl.map((c) => c.agent_id))].join(', ')}`
  );
  return (
    <>
      <Card title="Questions and answers">
        <div className="table-wrap">
          <table>
            <thead>
              <tr><th>#</th><th>Topic</th><th>Answer</th><th>Effect</th><th>Question by</th><th>Homes</th><th>Options shown</th></tr>
            </thead>
            <tbody>
              {(x.answers || []).length === 0 && <tr><td colSpan="7" className="muted">No answers yet</td></tr>}
              {(x.answers || []).map((a, i) => (
                <tr key={i}>
                  <td>{i + 1}</td>
                  <td>{a.topic}</td>
                  <td>{a.label === 'No preference' ? <Badge>no preference</Badge> : a.label}</td>
                  <td className="muted">{ANSWER_MODE[a.mode || 'filter']}</td>
                  <td>{a.chosen_by}</td>
                  <td>{a.candidates_before} &rarr; {a.candidates_after}</td>
                  <td className="muted">{(a.options_shown || []).map((o) => o.label).join('; ')}</td>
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
            ['Status', sr.status],
            ['Pool', sr.pool_size],
            ['After menu selections', sr.after_menu_selections],
            ['Ranking-only answers', <BulletList items={sr.preference_answers_used_for_ranking} />],
            ['Hard comment requirements', <BulletList items={sr.hard_comment_requirements} />],
            ['Soft comment preferences', <BulletList items={sr.soft_comment_preferences} />],
            ['After hard comment filters', sr.after_hard_comment_filters],
            ['Budget stretch ceiling', sr.stretch_ceiling ? money(sr.stretch_ceiling) : 'none'],
            ['Skipped (at capacity)', <BulletList items={sr.skipped_at_capacity} />],
            ['Shared with other agents', <BulletList items={shared} />],
            ['Excluded by comment filters', <BulletList items={excluded} />],
            ['Ranking rule', sr.ranking_rule],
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
                    <td>{h.by_user}</td><td className="muted">{h.reason}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p style={{ marginTop: 12 }}><b>Property claims</b></p>
          <div className="table-wrap">
            <table>
              <thead><tr><th>Property</th><th>Agent</th><th>Since</th><th>Released</th></tr></thead>
              <tbody>
                {d.claims.length === 0 && <tr><td colSpan="4" className="muted">None</td></tr>}
                {d.claims.map((c) => (
                  <tr key={c.id}>
                    <td>{c.property_number}</td><td>{c.agent_id}</td>
                    <td>{when(c.created_at)}</td>
                    <td>{c.released_at ? when(c.released_at) : <Badge tone="ok">active</Badge>}</td>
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
  const ag = useLoader(() => adminApi.agents(), [], 15000);
  const agents = ag.data?.agents || [];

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
  const assigned = d.assigned_agent;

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
                <Badge>{stageLabel(s.stage)}</Badge>
                {s.needs_review && <Badge tone="warn">comment needs review</Badge>}
                <span className="muted small">Created {ago(s.created_at)} &middot; updated {ago(s.updated_at)}</span>
              </div>
            </div>
          </div>
          <div>
            {assigned ? (
              <div className="agent-line" style={{ margin: 0 }}>
                <Avatar name={assigned.name} />
                <div><b>{shortAgent(assigned.name)}</b><div className="muted small">assigned agent</div></div>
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
        <SummaryTab d={d} agents={agents} canEdit={canEdit} reload={reload}
          openProperty={setPropNumber} goAudit={() => setTab('audit')} />
      ) : (
        <AuditTab d={d} />
      )}

      {propNumber && <PropertyDialog number={propNumber} onClose={() => setPropNumber(null)} />}
    </>
  );
}