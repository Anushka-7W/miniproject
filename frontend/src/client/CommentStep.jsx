import { useState } from 'react';

const MAX = 1000;

export default function CommentStep({ busy, onSubmit }) {
  const [text, setText] = useState('');
  return (
    <div className="panel" style={{ display: 'grid', gap: 10 }}>
      <label htmlFor="c-comment" className="sr-only">Additional comments</label>
      <textarea id="c-comment" className="textarea" value={text} maxLength={MAX} rows={4}
        placeholder="For example: car parking, close to a metro station, moving next month"
        onChange={(e) => setText(e.target.value)} />
      <div className="muted" style={{ fontSize: 13 }}>{text.length}/{MAX}</div>
      <div className="opt-tools">
        <button className="btn primary" disabled={busy || !text.trim()} onClick={() => onSubmit(text)}>
          Send and see homes
        </button>
        <button className="btn" disabled={busy} onClick={() => onSubmit('')}>Skip and see homes</button>
      </div>
    </div>
  );
}