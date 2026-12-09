import { useCallback, useEffect, useState } from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';
import { agentApi, setAgentUnauthorizedHandler } from '../api/agentApi.js';
import { Avatar, shortAgent } from '../admin/ui.jsx';
import AgentLogin from './AgentLogin.jsx';
import AgentDashboard from './AgentDashboard.jsx';
import AgentEnquiry from './AgentEnquiry.jsx';

const shell = { minHeight: '100vh', background: '#f5f7fb' };
const header = {
  background: '#1f305e', color: '#ffffff', display: 'flex', alignItems: 'center',
  justifyContent: 'space-between', gap: 12, padding: '12px 20px', flexWrap: 'wrap',
};
const main = { maxWidth: 1180, margin: '0 auto', padding: '20px 16px 48px' };

export default function AgentApp() {
  const [agent, setAgent] = useState(null);
  const [checking, setChecking] = useState(true);

  useEffect(() => {
    setAgentUnauthorizedHandler(() => setAgent(null));
    agentApi.me().then(setAgent).catch(() => setAgent(null)).finally(() => setChecking(false));
    return () => setAgentUnauthorizedHandler(null);
  }, []);

  const logout = useCallback(async () => {
    try {
      await agentApi.logout();
    } catch {
      /* session may already be gone */
    }
    setAgent(null);
  }, []);

  if (checking) return <p className="muted" style={{ padding: 16 }}>Loading...</p>;
  if (!agent) return <AgentLogin onLoggedIn={setAgent} />;

  return (
    <div style={shell}>
      <header style={header}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, fontWeight: 700, fontSize: 18 }}>
          <span aria-hidden="true">&#8962;</span>
          <span>Haven</span>
          <span style={{ fontWeight: 400, opacity: 0.75, fontSize: 14 }}>Agent dashboard</span>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
          <Avatar name={agent.name} size={32} />
          <span>{shortAgent(agent.name)}</span>
          <button className="btn small" type="button" onClick={logout}>Sign out</button>
        </div>
      </header>
      <main style={main}>
        <Routes>
          <Route path="agent" element={<AgentDashboard agent={agent} />} />
          <Route path="agent/enquiries/:ref" element={<AgentEnquiry />} />
          <Route path="*" element={<Navigate to="/admin/agent" replace />} />
        </Routes>
      </main>
    </div>
  );
}