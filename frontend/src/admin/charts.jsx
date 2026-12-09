/* Tiny dependency-free charts. */

/* Area trend. Defaults to the light blue used on the dark hero panel. */
export function Trend({ data, color = '#b5d1ec' }) {
  const max = Math.max(1, ...data.map((d) => d.value));
  const n = data.length;
  const pts = data.map((d, i) => ({
    x: n === 1 ? 50 : (i / (n - 1)) * 100,
    y: 90 - (d.value / max) * 78,
  }));
  const line = pts.map((p, i) => `${i ? 'L' : 'M'}${p.x},${p.y}`).join(' ');
  const area = `${line} L100,100 L0,100 Z`;
  return (
    <div role="img" aria-label="Enquiries per day, last 7 days">
      <div className="trend">
        <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
          <defs>
            <linearGradient id="trendFill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0" stopColor={color} stopOpacity="0.45" />
              <stop offset="1" stopColor={color} stopOpacity="0" />
            </linearGradient>
          </defs>
          <path d={area} fill="url(#trendFill)" />
          <path d={line} fill="none" stroke={color} strokeWidth="2" vectorEffect="non-scaling-stroke"
            strokeLinejoin="round" strokeLinecap="round" />
        </svg>
        {pts.map((p, i) => (
          <span key={i} className={`dot ${i === n - 1 ? 'last' : ''}`} style={{ left: `${p.x}%`, top: `${p.y}%` }} />
        ))}
      </div>
      <div className="trend-lbls">
        {data.map((d, i) => (
          <span key={d.label + i}><b>{d.value}</b>{d.label}</span>
        ))}
      </div>
    </div>
  );
}

export function StackBar({ segments }) {
  const live = segments.filter((s) => s.value > 0);
  const total = live.reduce((n, s) => n + s.value, 0);
  return (
    <>
      <div className="stackbar" role="img" aria-label="Enquiry pipeline">
        {live.map((s) => (
          <i key={s.label} title={`${s.label}: ${s.value}`}
            style={{ width: `${(s.value / total) * 100}%`, background: s.color }} />
        ))}
      </div>
      <ul className="legend">
        {segments.map((s) => (
          <li key={s.label}>
            <i style={{ background: s.color }} />
            {s.label}
            <b>{s.value}</b>
          </li>
        ))}
      </ul>
    </>
  );
}

export function Donut({ value, total, label }) {
  const pct = total ? Math.round((value / total) * 100) : 0;
  return (
    <div className="donut" role="img" aria-label={`${pct}% ${label}`}
      style={{ background: `conic-gradient(var(--navy) 0 ${pct}%, var(--sky) 0)` }}>
      <div>
        <div>
          <b>{pct}%</b>
          <br />
          <span>{label}</span>
        </div>
      </div>
    </div>
  );
}