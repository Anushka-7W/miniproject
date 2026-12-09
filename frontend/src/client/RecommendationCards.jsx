import { useState } from 'react';

function money(v) {
  return `Rs.${Number(v).toLocaleString('en-IN')}`;
}

function RecCard({ card }) {
  const [expanded, setExpanded] = useState(false);
  const [copied, setCopied] = useState(false);
  const f = card.fields || {};
  const rows = (card.details || []).filter((d) => d.label !== 'Note');

  async function copy() {
    try {
      await navigator.clipboard.writeText(card.summary);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      setCopied(false);
    }
  }

  return (
    <article className="rec-card" style={{ animationDelay: `${(card.reveal_order || 0) * 120}ms` }}>
      <div className="rec-top">
        <div className="rec-rank">Match {card.position} of {card.total}</div>
        <h3 className="rec-title">{card.title}</h3>
        {card.subtitle && <div className="rec-sub">{card.subtitle}</div>}
        {f.monthly_rent != null && (
          <div className="rec-rent">{money(f.monthly_rent)} <small>/ month</small></div>
        )}
      </div>
      <div className="rec-body">
        <div className="chips">
          {f.bedrooms != null && <span className="chip">{f.bedrooms} BHK</span>}
          {f.bathrooms != null && <span className="chip">{f.bathrooms} bath</span>}
          {f.area_sqft != null && <span className="chip">{f.area_sqft} sq ft</span>}
          {f.parking && f.parking !== 'None' && <span className="chip">{f.parking} parking</span>}
        </div>

        {card.highlights?.length > 0 && (
          <ul className="checks">{card.highlights.slice(0, 2).map((h, i) => <li key={i}>{h}</li>)}</ul>
        )}
        {card.tradeoffs?.length > 0 && (
          <ul className="notes">{card.tradeoffs.slice(0, 2).map((t, i) => <li key={i}>{t}</li>)}</ul>
        )}
        {card.in_demand && (
          <div className="notice">Other clients are also interested in this home.</div>
        )}

        {expanded && (
          <dl className="rec-details">
            {rows.map((d, i) => (
              <div key={i} style={{ display: 'contents' }}>
                <dt>{d.label}</dt>
                <dd>{d.value}</dd>
              </div>
            ))}
          </dl>
        )}

        <div className="rec-actions">
          <button className="btn small ghost" onClick={() => setExpanded((v) => !v)}>
            {expanded ? 'Hide details' : 'More details'}
          </button>
          <button className="btn small" onClick={copy}>{copied ? 'Copied' : 'Copy summary'}</button>
        </div>
      </div>
    </article>
  );
}

export default function RecommendationCards({ cards }) {
  return (
    <div className="rec-grid">
      {cards.map((c) => <RecCard key={c.card_id} card={c} />)}
    </div>
  );
}