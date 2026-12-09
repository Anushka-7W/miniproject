import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { agentApi } from '../api/agentApi.js';
import { useLoader } from '../admin/hooks.js';
import {
  Avatar, Badge, BulletList, Card, ErrorNote, KV, Loading, StatusBadge,
  ago, money, requirementText, stageLabel, when,
} from '../admin/ui.jsx';

const BACK = '/admin/agent';
const EFFECT = { filter: 'narrowed the search', preference: 'used to rank homes', profile: 'noted for you' };
const yn = (v) => (v ? 'Yes' : 'No');
const telHref = (p) => `tel:${String(p || '').replace(/[^\d+]/g, '')}`;

function FollowUp({ d, onDone }) {
  const ref = d.summary.session_ref;
  const [note, setNote] = useState('');
  const [msg, setMsg] = useState(null);
  const [busy, setBusy] = useState(false);

  async function save(markFollowed) {
    if (!markFollowed && !note.trim()) {
      setMsg({ bad: true, text: 'Write a note first.' });
      return;
    }
    setBusy(true);
    setMsg(null);
    try {
      await agentApi.addNote(ref, { note, followed_up: markFollowed });
      setNote('');
      setMsg({ bad: false, text: markFollowed ? 'Marked as followed up.' : 'Note saved.' });
      onDone();
    } catch (e) {
      setMsg({ bad: true, text: e.message });
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      {d.followup ? (
        <p className="small" style={{ marginBottom: 8 }}>
          <Badge tone="ok">Followed up</Badge> {ago(d.followup.at)}
          {d.followup.note ? `: ${d.followup.note}` : ''}
        </p>
      ) : (
        d.summary.status !== 'closed' && (
          <p className="small" style={{ marginBottom: 8 }}><Badge tone="warn">Follow-up due</Badge></p>
        )
      )}
      <textarea className="textarea" rows={3} maxLength={1000} value={note}
        placeholder="Your note (internal, never shown to the client)" onChange={(e) => setNote(e.target.value)} />
      <div className="bar" style={{ marginTop: 8 }}>
        <button type="button" className="btn primary small" disabled={busy} onClick={() => save(true)}>
          Mark followed up
        </button>
        <button type="button" className="btn small" disabled={busy} onClick={() => save(false)}>
          Save note only
        </button>
      </div>
      {msg && <p className={msg.bad ? 'error-text' : 'muted small'}>{msg.text}</p>}
      {d.notes.length > 0 && (
        <div style={{ marginTop: 12 }}>
          <p className="muted small" style={{ marginBottom: 4 }}>Your notes</p>
          <ul className="plain-list small">
            {d.notes.map((n, i) => (
              <li key={i}><span className="muted">{ago(n.at)}:</span> {n.text}</li>
            ))}
          </ul>
        </div>
      )}
    </>
  );
}

function CommentCard({ c }) {
  if (!c) return null;
  const items = c.items || [];
  const toConfirm = [
    ...(c.needs_clarification || []),
    ...items.filter((i) => i.status !== 'confirmed').map((i) => `${i.label}${i.note ? ` - ${i.note}` : ''}`),
    ...(c.contradictions || []).map((x) => `Contradiction: ${x.text}${x.reason ? ` - ${x.reason}` : ''}`),
  ];
  return (
    <Card title="Client comment">
      {c.original ? <blockquote className="quote">{c.original}</blockquote> : <p className="muted">No comment.</p>}
      {items.length > 0 && (
        <div className="chips-inline" style={{ marginTop: 10 }}>
          {items.map((i, idx) => (
            <span key={idx} className={`tag ${i.status === 'confirmed' ? '' : 'warn'}`}>
              {i.label}{i.strength === 'firm' ? ' \u00b7 required' : ''}
            </span>
          ))}
        </div>
      )}
      {c.budget_flexibility && (
        <p className="small" style={{ marginTop: 8 }}>
          <b>Budget flexibility:</b> {c.budget_flexibility.level}
          {c.budget_flexibility.note ? ` - ${c.budget_flexibility.note}` : ''}
        </p>
      )}
      {c.move_in_timeline && (
        <p className="small"><b>Move-in timeline:</b> {c.move_in_timeline.text}</p>
      )}
      {toConfirm.length > 0 && (
        <div style={{ marginTop: 10 }}>
          <p><b>Please confirm with the client</b></p>
          <BulletList items={toConfirm} />
        </div>
      )}
      {(c.unmapped || []).length > 0 && (
        <div style={{ marginTop: 10 }}>
          <p><b>Other notes (not in our property data)</b></p>
          <BulletList items={c.unmapped} render={(u) => u.text} />
        </div>
      )}
    </Card>
  );
}

function HomeCard({ m }) {
  const p = m.property;
  return (
    <div className="home-card" style={{ cursor: 'default', textAlign: 'left' }}>
      <div className="home-top">
        <span className="rank">#{m.rank}</span>
        <span className="muted">{m.property_number}</span>
      </div>
      {p ? (
        <>
          <div className="home-title">{p.bedrooms} BHK {p.property_type}</div>
          <div className="muted small">{p.location}</div>
          <div className="home-rent">{money(p.rent)}<small> /mo</small></div>
          <Badge tone={p.availability === 'Available' ? 'ok' : 'warn'}>{p.availability}</Badge>
        </>
      ) : <div className="muted small">Home details are not available.</div>}
      <div className="chips-inline">
        {(m.highlights || []).slice(0, 3).map((h, i) => <span className="tag" key={i}>{h}</span>)}
        {(m.tradeoffs || []).map((t, i) => <span className="tag warn" key={`t${i}`}>{t}</span>)}
      </div>
      {m.why && <p className="muted small" style={{ marginTop: 6 }}>{m.why}</p>}
      {p && (
        <details className="fold">
          <summary>Full details</summary>
          <KV rows={[
            ['Apartment', p.apartment],
            ['Deposit', money(p.deposit)],
            ['Rent negotiable', yn(p.negotiable)],
            ['Furnishing', p.furnished],
            ['Parking', p.parking],
            ['Pet friendly', yn(p.pet_friendly)],
            ['Bathrooms', p.bathrooms],
            ['Area (sq ft)', p.area_sqft],
            ['Floor', p.floor],
            ['Nearest metro', p.nearest_metro ? `${p.nearest_metro}${p.metro_distance_km != null ? `, ${p.metro_distance_km} km` : ''}` : ''],
            ['Amenities', (p.amenities || []).join(', ')],
          ]} />
        </details>
      )}
    </div>
  );
}

export default function AgentEnquiry() {
  const { ref } = useParams();
  const [tab] = useState('summary'); // eslint-disable-line no-unused-vars
  const { data: d, error, loading, reload } = useLoader(() => agentApi.enquiry(ref), [ref], 5000);

  if (loading && !d) return <Loading />;
  if (!d) {
    return (
      <>
        <p><Link to={BACK}>&larr; All my clients</Link></p>
        <ErrorNote message={error || 'Enquiry not found'} />
      </>
    );
  }

  const s = d.summary;
  const chosen = d.answers.filter((a) => !a.skipped && a.mode === 'filter');
  const skipped = d.answers.filter((a) => a.skipped);
  const noMatch = d.outcome === 'not_found';

  return (
    <>
      <p style={{ marginBottom: 12 }}><Link to={BACK}>&larr; All my clients</Link></p>
      <ErrorNote message={error} />

      <Card>
        <div className="head-card">
          <div className="head-main">
            <Avatar name={s.customer_name} size={52} />
            <div>
              <h2>{s.customer_name}</h2>
              <div className="muted">
                <a href={telHref(s.customer_phone)}>{s.customer_phone}</a> &middot; {s.session_ref}
              </div>
              <div className="head-meta">
                <StatusBadge status={s.status} />
                <Badge>{stageLabel(s.stage)}</Badge>
                {s.status !== 'closed' && !s.followed_up && <Badge tone="warn">Follow-up due</Badge>}
                <span className="muted small">
                  Assigned {ago(s.assigned_at)} &middot; enquiry started {ago(s.created_at)}
                </span>
              </div>
            </div>
          </div>
          <div>
            <a className="btn primary" href={telHref(s.customer_phone)}>Call client</a>
          </div>
        </div>
      </Card>

      <div className="detail-grid" style={{ marginTop: 16 }}>
        <div>
          <Card title="Looking for">
            {requirementText(s) && <p style={{ marginBottom: 8 }}><b>{requirementText(s)}</b></p>}
            <div className="chips-inline">
              {chosen.length === 0 && <span className="muted">No menu choices yet</span>}
              {chosen.map((a, i) => <span className="tag" key={i}><em>{a.topic}</em>{a.label}</span>)}
              {skipped.map((a, i) => <span className="tag mute" key={`s${i}`}>{a.topic}: any</span>)}
            </div>
            {(d.preference_answers.length > 0 || d.profile_answers.length > 0) && (
              <div style={{ marginTop: 12 }}>
                {d.preference_answers.length > 0 && (
                  <p className="small">
                    <span className="muted">Nice to have: </span>
                    {d.preference_answers.map((t, i) => <span className="tag" key={i} style={{ marginRight: 4 }}>{t}</span>)}
                  </p>
                )}
                {d.profile_answers.length > 0 && (
                  <p className="small" style={{ marginTop: 6 }}>
                    <span className="muted">About the client: </span>
                    {d.profile_answers.map((t, i) => <span className="tag mute" key={i} style={{ marginRight: 4 }}>{t}</span>)}
                  </p>
                )}
              </div>
            )}
          </Card>

          <CommentCard c={d.comment} />

          <Card title={noMatch ? `Alternatives shown, no exact match (${d.matches.length})` : `Recommended homes (${d.matches.length})`}>
            {d.matches.length === 0 ? (
              <p className="muted">No homes were recommended.</p>
            ) : (
              <div className="hscroll">
                {d.matches.map((m) => <HomeCard key={m.property_number} m={m} />)}
              </div>
            )}
          </Card>

          <Card title="Conversation with the client">
            <div className="table-wrap">
              <table>
                <thead><tr><th>#</th><th>Question</th><th>Answer</th><th>Effect</th><th>Homes left</th></tr></thead>
                <tbody>
                  {d.answers.length === 0 && <tr><td colSpan="5" className="muted">No answers yet</td></tr>}
                  {d.answers.map((a, i) => (
                    <tr key={i}>
                      <td>{i + 1}</td>
                      <td>{a.topic}</td>
                      <td>{a.skipped ? <Badge>no preference</Badge> : a.label}</td>
                      <td className="muted">{EFFECT[a.mode] || a.mode}</td>
                      <td>{a.homes_left ?? '-'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>

          <Card>
            <details className="fold">
              <summary>Agent brief</summary>
              <pre className="pre">{d.brief || 'Not generated yet'}</pre>
            </details>
          </Card>
        </div>

        <div>
          <Card title="Follow-up and notes">
            <FollowUp d={d} onDone={reload} />
          </Card>

          <Card title="Client history">
            {d.previous.length === 0 ? (
              <p className="muted">No earlier enquiries from this phone number.</p>
            ) : (
              <ul className="plain-list small">
                {d.previous.map((p) => (
                  <li key={p.session_ref} style={{ marginBottom: 8 }}>
                    {p.mine
                      ? <Link to={`${BACK}/enquiries/${p.session_ref}`}>{p.session_ref}</Link>
                      : <span>{p.session_ref}</span>}{' '}
                    <StatusBadge status={p.status} />
                    <div className="muted">
                      {ago(p.created_at)}
                      {requirementText(p) ? ` \u00b7 ${requirementText(p)}` : ''}
                      {p.agent_name ? ` \u00b7 agent: ${p.agent_name}` : ''}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </Card>

          <Card title="Assignment history">
            {d.history.length === 0 ? (
              <p className="muted">No assignment records.</p>
            ) : (
              <ul className="plain-list small">
                {d.history.map((h, i) => (
                  <li key={i} style={{ marginBottom: 6 }}>
                    <span className="muted">{when(h.at)}</span>{' '}
                    {h.kind === 'auto' ? 'Auto-assigned to' : 'Assigned to'} <b>{h.agent_name}</b>
                    {h.previous_agent_name ? ` (was ${h.previous_agent_name})` : ''}
                    {h.by && h.kind !== 'auto' ? ` by ${h.by}` : ''}
                    {h.reason ? <span className="muted"> - {h.reason}</span> : null}
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      </div>
    </>
  );
}