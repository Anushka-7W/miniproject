import { useCallback, useEffect, useState } from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';
import { adminApi, setUnauthorizedHandler } from '../api/adminApi.js';
import { AdminContext } from './AdminContext.jsx';
import AdminLogin from './AdminLogin.jsx';
import AdminLayout from './AdminLayout.jsx';
import Overview from './Overview.jsx';
import EnquiryList from './EnquiryList.jsx';
import EnquiryDetail from './EnquiryDetail.jsx';
import Agents from './Agents.jsx';
import Properties from './Properties.jsx';

export default function AdminApp() {
  const [user, setUser] = useState(null);
  const [checking, setChecking] = useState(true);

  useEffect(() => {
    setUnauthorizedHandler(() => setUser(null));
    adminApi.me().then(setUser).catch(() => setUser(null)).finally(() => setChecking(false));
    return () => setUnauthorizedHandler(() => {});
  }, []);

  const logout = useCallback(async () => {
    try {
      await adminApi.logout();
    } catch {
      /* session may already be gone */
    }
    setUser(null);
  }, []);

  if (checking) return <p className="muted" style={{ padding: 16 }}>Loading...</p>;
  if (!user) return <AdminLogin onLoggedIn={setUser} />;

  return (
    <AdminContext.Provider value={{ user }}>
      <Routes>
        <Route element={<AdminLayout onLogout={logout} />}>
          <Route index element={<Overview />} />
          <Route path="enquiries" element={<EnquiryList />} />
          <Route path="enquiries/:ref" element={<EnquiryDetail />} />
          <Route path="agents" element={<Agents />} />
          <Route path="properties" element={<Properties />} />
          <Route path="*" element={<Navigate to="/admin" replace />} />
        </Route>
      </Routes>
    </AdminContext.Provider>
  );
}