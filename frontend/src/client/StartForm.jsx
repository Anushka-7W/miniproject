import { useState } from 'react';

export default function StartForm({ onStart, busy, error }) {
  const [name, setName] = useState('');
  const [phone, setPhone] = useState('');
  const [localError, setLocalError] = useState('');

  function submit(e) {
    e.preventDefault();
    const n = name.trim();
    const p = phone.trim();
    if (!n) return setLocalError('Please enter your name.');
    if (!/^[0-9+()\-\s]{7,20}$/.test(p)) {
      return setLocalError('Enter a valid phone number (7 to 20 digits; + ( ) - allowed).');
    }
    setLocalError('');
    onStart(n, p);
  }

  return (
    <form className="panel start-form" onSubmit={submit} noValidate>
      <div className="field">
        <label htmlFor="c-name">Your name</label>
        <input id="c-name" className="input" value={name} maxLength={80} autoComplete="name"
          onChange={(e) => setName(e.target.value)} />
      </div>
      <div className="field">
        <label htmlFor="c-phone">Phone number</label>
        <input id="c-phone" className="input" value={phone} inputMode="tel" autoComplete="tel"
          onChange={(e) => setPhone(e.target.value)} />
      </div>
      {(localError || error) && <p className="error-text" role="alert">{localError || error}</p>}
      <button className="btn primary" disabled={busy}>
        {busy ? 'Starting...' : 'Start finding my home'}
      </button>
    </form>
  );
}