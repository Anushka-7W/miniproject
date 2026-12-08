import { NavLink, Link, Outlet } from 'react-router-dom';
import { adminApi } from '../api/adminApi.js';
import { useAdmin } from './AdminContext.jsx';
import { useLoader } from './hooks.js';
import { Avatar } from './ui.jsx';

const ICONS = {
  overview: <path d="M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z" />,
  enquiries: <path d="M4 5h16v11H8l-4 4zM8 9h8M8 12h5" />,
  agents: <path d="M12 12a4 4 0 100-8 4 4 0 000 8zM4 21c0-4 4-6 8-6s8 2 8 6" />,
  properties: <path d="M3 11l9-8 9 8M5 10v11h14V10M10 21v-6h4v6" />,
};

function Icon({ name }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {ICONS[name]}
    </svg>
  );
}

export default function AdminLayout({ onLogout }) {
  const { user } = useAdmin();
  const ov = useLoader(() => adminApi.overview(), [], 15000);
  const waiting = ov.data?.unassigned_enquiries || 0;
  const today = new Date().toLocaleDateString('en-IN', { weekday: 'long', day: 'numeric', month: 'long' });

  return (
    <div className="adm">
      <aside className="adm-side">
        <div className="adm-brand">
          <span className="mark" aria-hidden="true">&#8962;</span>
          <span>Haven<small>Staff console</small></span>
        </div>
        <nav className="adm-nav" aria-label="Admin sections">
          <span className="nav-label">Workspace</span>
          <NavLink to="/admin" end><Icon name="overview" />Overview</NavLink>
          <NavLink to="/admin/enquiries">
            <Icon name="enquiries" />Enquiries
            {waiting > 0 && <span className="nav-n" title="Waiting for an agent">{waiting}</span>}
          </NavLink>
          <NavLink to="/admin/agents"><Icon name="agents" />Agents</NavLink>
          <NavLink to="/admin/properties"><Icon name="properties" />Properties</NavLink>
        </nav>
        <div className="adm-links"><Link to="/">Open client site</Link></div>
        <div className="adm-foot">
          <Avatar name={user.username} size={34} />
          <div className="who"><b>{user.username}</b><span>{user.role}</span></div>
          <button className="btn small" onClick={onLogout}>Sign out</button>
        </div>
      </aside>

      <div className="adm-body">
        <header className="adm-top">
          <span className="date">{today}</span>
          <span className="muted small">Live data, refreshes automatically</span>
        </header>
        <main className="adm-main">
          <Outlet />
        </main>
      </div>
    </div>
  );
}