import { useMemo, useState } from 'react';

/* Option cards are built from whatever the backend returns for the current question.
   Home counts are deliberately not shown here; they appear only with the final results. */
export default function OptionCards({ question, busy, onChoose, onSkip, onBack }) {
  const [filter, setFilter] = useState('');

  const shown = useMemo(() => {
    const f = filter.trim().toLowerCase();
    return f ? question.options.filter((o) => o.label.toLowerCase().includes(f)) : question.options;
  }, [filter, question]);

  return (
    <div className="panel" aria-busy={busy}>
      {question.searchable && (
        <div className="field" style={{ marginBottom: 10 }}>
          <label htmlFor="opt-filter" className="sr-only">Filter options</label>
          <input id="opt-filter" className="input" placeholder="Type to filter options"
            value={filter} onChange={(e) => setFilter(e.target.value)} />
        </div>
      )}

      {shown.length === 0 ? (
        <p className="opt-empty">No options match that text.</p>
      ) : (
        <div className="opt-grid" role="list">
          {shown.map((o, i) => (
            <button key={o.index} role="listitem" className="opt-card" disabled={busy}
              style={{ animationDelay: `${Math.min(i, 8) * 40}ms` }}
              onClick={() => onChoose(o)}>
              <span className="opt-strip" aria-hidden="true" />
              <span className="opt-label">{o.label}</span>
            </button>
          ))}
        </div>
      )}

      <div className="opt-tools" style={{ marginTop: 12 }}>
        {question.can_skip && (
          <button className="btn small" disabled={busy} onClick={onSkip}>No preference</button>
        )}
        {question.can_go_back && (
          <button className="btn small ghost" disabled={busy} onClick={onBack}>&larr; Previous question</button>
        )}
      </div>
    </div>
  );
}