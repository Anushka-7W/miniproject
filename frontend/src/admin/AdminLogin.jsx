import { useId, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { adminApi } from '../api/adminApi.js';

export default function AdminLogin({ onLoggedIn }) {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [showPw, setShowPw] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const passRef = useRef(null);
  const uid = useId();
  const userId = `${uid}-user`;
  const passId = `${uid}-pass`;
  const errId = `${uid}-err`;

  async function submit(e) {
    e.preventDefault();
    if (busy) return;
    setBusy(true);
    setError('');
    try {
      const user = await adminApi.login(username.trim(), password);
      setPassword('');
      setDone(true);
      // brief confirmation before the dashboard replaces this screen
      setTimeout(() => onLoggedIn(user), 600);
    } catch (err) {
      setError(err.message || 'Could not sign in. Check your details and try again.');
      setBusy(false);
      passRef.current?.focus();
    }
  }

  const label = done ? 'Signed in' : busy ? 'Signing in...' : 'Sign in';

  return (
    <div className="login-wrap">
      <aside className="login-side" aria-hidden="true">
        <div className="login-brand">
          <span className="mark">&#8962;</span>
          <span>Haven</span>
        </div>
        <div className="login-pitch">
          <h2>Every enquiry, agent and home in one place.</h2>
          <ul>
            <li>See what needs an agent right now</li>
            <li>Track workload across your team</li>
            <li>Browse and manage available homes</li>
          </ul>
        </div>
        <p className="login-foot">Haven staff console</p>
      </aside>

      <main className="login-main">
        <div className="login-brand login-brand-sm">
          <span className="mark" aria-hidden="true">&#8962;</span>
          <span>Haven</span>
        </div>

        <form className="login-form" onSubmit={submit} noValidate={false}
          aria-describedby={error ? errId : undefined}>
          <div className="login-head">
            <h1>Admin sign in</h1>
            <p>Use your staff account to open the dashboard.</p>
          </div>

          <div className="field">
            <label htmlFor={userId}>Username</label>
            <input id={userId} className="input" value={username} autoComplete="username"
              autoFocus required disabled={busy} aria-invalid={error ? 'true' : undefined}
              onChange={(e) => setUsername(e.target.value)} />
          </div>

          <div className="field">
            <label htmlFor={passId}>Password</label>
            <div className="pw">
              <input id={passId} ref={passRef} className="input" type={showPw ? 'text' : 'password'}
                value={password} autoComplete="current-password" required disabled={busy}
                aria-invalid={error ? 'true' : undefined}
                onChange={(e) => setPassword(e.target.value)} />
              <button type="button" className="pw-toggle" onClick={() => setShowPw((v) => !v)}
                aria-controls={passId} aria-label={showPw ? 'Hide password' : 'Show password'}>
                {showPw ? 'Hide' : 'Show'}
              </button>
            </div>
          </div>

          <div className="login-status" aria-live="polite">
            {error && <p id={errId} className="login-error" role="alert">{error}</p>}
            {done && <p className="login-ok">Signed in. Opening your dashboard...</p>}
          </div>

          <button className={`btn primary login-submit ${done ? 'ok' : ''}`} disabled={busy}>
            {busy && !done && <span className="spinner" aria-hidden="true" />}
            {label}
          </button>

          <Link to="/" className="login-back">Back to the client site</Link>
        </form>
      </main>
    </div>
  );
}