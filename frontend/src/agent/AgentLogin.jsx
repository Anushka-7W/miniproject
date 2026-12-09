import { useState } from 'react';
import { Link } from 'react-router-dom';
import { agentApi } from '../api/agentApi.js';
import { ErrorNote } from '../admin/ui.jsx';

export default function AgentLogin({ onLoggedIn }) {
  const [agentId, setAgentId] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setError('');
    setBusy(true);
    try {
      const profile = await agentApi.login(agentId.trim(), password);
      onLoggedIn(profile);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div style={{ minHeight: '100vh', display: 'grid', placeItems: 'center', padding: 16, background: '#f5f7fb' }}>
      <form className="acard" onSubmit={submit} style={{ width: '100%', maxWidth: 380, display: 'grid', gap: 14 }}>
        <div>
          <div style={{ color: '#1f305e', fontWeight: 700, fontSize: 20 }}>&#8962; Haven</div>
          <h1 style={{ margin: '6px 0 0', fontSize: 22 }}>Agent sign in</h1>
          <p className="muted small" style={{ marginTop: 4 }}>See the clients assigned to you.</p>
        </div>
        <div className="field">
          <label htmlFor="ag-id">Agent ID</label>
          <input id="ag-id" className="input" value={agentId} autoComplete="username"
            onChange={(e) => setAgentId(e.target.value)} maxLength={40} />
        </div>
        <div className="field">
          <label htmlFor="ag-pw">Password</label>
          <input id="ag-pw" className="input" type="password" value={password} autoComplete="current-password"
            onChange={(e) => setPassword(e.target.value)} maxLength={256} />
        </div>
        <ErrorNote message={error} />
        <button className="btn primary" disabled={busy || !agentId.trim() || !password}>
          {busy ? 'Signing in...' : 'Sign in'}
        </button>
        <p className="muted small"><Link to="/admin">Admin sign in</Link></p>
      </form>
    </div>
  );
}