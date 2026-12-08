import { useState } from 'react';

/* "What we understood". The number of matches is passed only once results exist. */
export default function SummaryPanel({ answered, matches }) {
  const [open, setOpen] = useState(false);
  const complete = matches !== null && matches !== undefined;
  const segments = Math.max(4, answered.length + (complete ? 0 : 1));

  return (
    <section className={`summary ${open ? 'open' : ''}`} aria-label="What we understood">
      <button className="summary-toggle" onClick={() => setOpen((v) => !v)} aria-expanded={open}>
        <span>What we understood</span>
        <span className="chev" aria-hidden="true">{open ? '\u25B2' : '\u25BC'}</span>
      </button>
      <div className="summary-body">
        <div className="progress" aria-hidden="true">
          {Array.from({ length: segments }).map((_, i) => (
            <i key={i} className={complete || i < answered.length ? 'on' : ''} />
          ))}
        </div>
        {answered.length === 0 ? (
          <p className="muted" style={{ fontSize: 14 }}>Your choices will appear here.</p>
        ) : (
          answered.map((a, i) => (
            <div className="sum-item" key={`${a.topic}-${i}`}>
              <span>{a.topic}</span>
              <div className="sum-chip">{a.answer}</div>
            </div>
          ))
        )}
        {complete && matches > 0 && (
          <div className="sum-matches">
            <strong>{matches}</strong> {matches === 1 ? 'home matches' : 'homes match'} your choices
          </div>
        )}
      </div>
    </section>
  );
}