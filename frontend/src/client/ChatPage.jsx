import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { clientApi } from '../api/clientApi.js';
import Bubble, { TypingBubble } from './Bubble.jsx';
import StartForm from './StartForm.jsx';
import OptionCards from './OptionCards.jsx';
import CommentStep from './CommentStep.jsx';
import SummaryPanel from './SummaryPanel.jsx';
import RecommendationCards from './RecommendationCards.jsx';
import AckCard from './AckCard.jsx';

export default function ChatPage() {
  const [phase, setPhase] = useState('start'); // start | questions | comment | loading | results | expired
  const [token, setToken] = useState('');
  const [name, setName] = useState('');
  const [steps, setSteps] = useState([]); // completed questions: { text, answer }
  const [current, setCurrent] = useState(null);
  const [answered, setAnswered] = useState([]);
  const [commentText, setCommentText] = useState(null); // null = not sent yet
  const [understood, setUnderstood] = useState(null);
  const [recs, setRecs] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const bottomRef = useRef(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [phase, steps.length, current, recs, understood, error]);

  function applyPayload(p) {
    setAnswered(p.answered || []);
    if (p.done) {
      setCurrent(null);
      setPhase('comment');
    } else {
      setCurrent(p.question);
      setPhase('questions');
    }
  }

  function handleError(e) {
    if (e.status === 401) {
      setPhase('expired');
      setError('');
    } else {
      setError(e.message);
    }
  }

  async function run(fn) {
    setBusy(true);
    setError('');
    try {
      await fn();
    } catch (e) {
      handleError(e);
    } finally {
      setBusy(false);
    }
  }

  const start = (n, phone) =>
    run(async () => {
      const res = await clientApi.start(n, phone);
      setToken(res.session_token);
      setName(n);
      setSteps([]);
      applyPayload(res);
    });

  const choose = (option) =>
    run(async () => {
      const res = await clientApi.answer(token, { action: 'choose', option_index: option.index });
      setSteps((s) => [...s, { text: current.text, answer: option.label }]);
      applyPayload(res);
    });

  const skip = () =>
    run(async () => {
      const res = await clientApi.answer(token, { action: 'skip' });
      setSteps((s) => [...s, { text: current.text, answer: 'No preference' }]);
      applyPayload(res);
    });

  const back = () =>
    run(async () => {
      const res = await clientApi.answer(token, { action: 'back' });
      setSteps((s) => s.slice(0, -1));
      applyPayload(res);
    });

  async function loadRecs() {
    setPhase('loading');
    try {
      const r = await clientApi.recommendations(token);
      setRecs(r);
      setPhase('results');
    } catch (e) {
      setPhase('comment');
      handleError(e);
    }
  }

  const submitComment = (text) =>
    run(async () => {
      if (commentText === null) {
        const res = await clientApi.comments(token, text);
        setCommentText(text);
        setUnderstood(text.trim() ? res.understood : null);
      }
      await loadRecs();
    });

  function restart() {
    setPhase('start');
    setToken('');
    setSteps([]);
    setCurrent(null);
    setAnswered([]);
    setCommentText(null);
    setUnderstood(null);
    setRecs(null);
    setError('');
  }

  const showSummary = phase !== 'start' && phase !== 'expired';
  const finalMatches =
    phase === 'results' && recs && recs.status === 'ok' && recs.total_matching > 0 ? recs.total_matching : null;
  const firstName = name.trim().split(/\s+/)[0];

  return (
    <div className="chat-app">
      <header className="chat-header">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true">&#8962;</span>
          <span className="brand-name">Haven</span>
        </div>
        <Link to="/admin">Staff</Link>
      </header>

      <div className="chat-layout">
        {showSummary && (
          <aside className="chat-aside">
            <SummaryPanel answered={answered} matches={finalMatches} />
          </aside>
        )}

        <main className="chat-main" aria-live="polite">
          <div className="hero">
            <div className="eyebrow">Find your home</div>
            <h1>Let us find it in a few quick taps</h1>
          </div>

          <Bubble>
            <p>Hi, I am Haven. I will ask a few quick questions. Just tap the card that fits.</p>
            {phase === 'start' && <p className="hint">Enter your details to begin.</p>}
          </Bubble>

          {phase === 'start' && (
            <div className="interaction"><StartForm onStart={start} busy={busy} error={error} /></div>
          )}

          {phase !== 'start' && (
            <Bubble role="user"><p>{name}</p></Bubble>
          )}

          {steps.map((s, i) => (
            <div key={i} style={{ display: 'contents' }}>
              <Bubble><p>{s.text}</p></Bubble>
              <Bubble role="user"><p>{s.answer}</p></Bubble>
            </div>
          ))}

          {phase === 'questions' && current && (
            <>
              <Bubble><p>{current.text}</p></Bubble>
              <div className="interaction">
                <OptionCards key={current.key + steps.length} question={current}
                  busy={busy} onChoose={choose} onSkip={skip} onBack={back} />
                {error && <p className="error-text" role="alert">{error}</p>}
              </div>
            </>
          )}

          {(phase === 'comment' || ((phase === 'loading' || phase === 'results') && commentText !== null)) && (
            <Bubble>
              <p>Is there anything else we should know? You can tell us in your own words, or skip this step.</p>
            </Bubble>
          )}

          {phase === 'comment' && commentText === null && (
            <div className="interaction">
              <CommentStep busy={busy} onSubmit={submitComment} />
              {error && <p className="error-text" role="alert">{error}</p>}
            </div>
          )}

          {commentText !== null && (
            <Bubble role="user"><p>{commentText.trim() ? commentText : 'Skipped'}</p></Bubble>
          )}

          {understood && (understood.applied?.length > 0 || understood.to_confirm?.length > 0) && (
            <Bubble>
              {understood.applied?.length > 0 && (
                <>
                  <p>Here's what I noted:</p>
                  <ul>{understood.applied.map((t, i) => <li key={i}>{t}</li>)}</ul>
                </>
              )}
              {understood.to_confirm?.length > 0 && (
                <>
                  <p style={{ marginTop: 8 }}>Your agent will confirm:</p>
                  <ul>{understood.to_confirm.map((t, i) => <li key={i}>{t}</li>)}</ul>
                </>
              )}
            </Bubble>
          )}

          {phase === 'comment' && commentText !== null && (
            <div className="interaction">
              <button className="btn primary" disabled={busy} onClick={() => run(loadRecs)}>Try again</button>
              {error && <p className="error-text" role="alert">{error}</p>}
            </div>
          )}

          {phase === 'loading' && <TypingBubble />}

          {phase === 'results' && recs && (
            <>
              <Bubble>
                {finalMatches !== null && (
                  <p className="count-line">
                    <strong>{finalMatches}</strong> {finalMatches === 1 ? 'home matches' : 'homes match'} your choices.
                  </p>
                )}
                <p>{recs.message}</p>
                {recs.notices?.map((n, i) => <p key={i} className="hint">{n}</p>)}
              </Bubble>

              {recs.cards?.length > 0 && <RecommendationCards cards={recs.cards} />}

              <Bubble>
                <p>All set{firstName ? `, ${firstName}` : ''}! I have passed your requirements to our team.</p>
              </Bubble>
              <div className="interaction">
                <AckCard name={name} token={token} initial={recs.assignment} />
                <div><button className="btn" onClick={restart}>Start a new search</button></div>
              </div>
            </>
          )}

          {phase === 'expired' && (
            <>
              <Bubble><p>Your session expired. Please start again.</p></Bubble>
              <div className="interaction"><button className="btn primary" onClick={restart}>Start over</button></div>
            </>
          )}

          <div ref={bottomRef} />
        </main>
      </div>
    </div>
  );
}