const BASE = import.meta.env.VITE_API_BASE || '';

let unauthorizedHandler = null;

/* AgentApp registers a callback; it runs when the server answers 401 (session expired). */
export function setAgentUnauthorizedHandler(fn) {
  unauthorizedHandler = typeof fn === 'function' ? fn : null;
}

function messageFrom(data, status) {
  const d = data && data.detail;
  if (typeof d === 'string') return d;
  if (Array.isArray(d)) {
    return d.map((x) => String(x.msg || '').replace(/^Value error, /, '')).join('; ');
  }
  return `Request failed (${status})`;
}

async function call(path, { method = 'GET', body } = {}) {
  const res = await fetch(`${BASE}/api/admin/agent${path}`, {
    method,
    credentials: 'include',
    headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'agent-dashboard' },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  let data = null;
  try {
    data = await res.json();
  } catch {
    data = null;
  }
  if (!res.ok) {
    if (res.status === 401 && path !== '/login' && unauthorizedHandler) unauthorizedHandler();
    const err = new Error(messageFrom(data, res.status));
    err.status = res.status;
    throw err;
  }
  return data;
}

export const agentApi = {
  login: (agent_id, password) => call('/login', { method: 'POST', body: { agent_id, password } }),
  logout: () => call('/logout', { method: 'POST' }),
  me: () => call('/me'),
  enquiries: () => call('/enquiries'),
  enquiry: (ref) => call(`/enquiries/${encodeURIComponent(ref)}`),
  addNote: (ref, body) => call(`/enquiries/${encodeURIComponent(ref)}/note`, { method: 'POST', body }),
};