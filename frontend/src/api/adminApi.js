const BASE = import.meta.env.VITE_API_BASE || '';

let unauthorizedHandler = null;

/* AdminApp registers a callback here; it runs when the server answers 401
  (session expired), so the app can return to the login screen. */
export function setUnauthorizedHandler(fn) {
  unauthorizedHandler = typeof fn === 'function' ? fn : null;
}

function messageFrom(data, status) {
  const d = data && data.detail;
  if (typeof d === 'string') return d;
  if (Array.isArray(d)) {
    return d
      .map((x) => {
        const field = Array.isArray(x.loc) ? x.loc.filter((p) => p !== 'body').join('.') : '';
        const msg = String(x.msg || '').replace(/^Value error, /, '');
        return field ? `${field}: ${msg}` : msg;
      })
      .join('; ');
  }
  return `Request failed (${status})`;
}

async function call(path, { method = 'GET', body, query } = {}) {
  let url = `${BASE}/api/admin${path}`;
  if (query) {
    const p = new URLSearchParams();
    Object.entries(query).forEach(([k, v]) => {
      if (v !== '' && v !== null && v !== undefined) p.set(k, String(v));
    });
    const s = p.toString();
    if (s) url += `?${s}`;
  }
  const res = await fetch(url, {
    method,
    credentials: 'include',
    headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'admin-dashboard' },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  let data = null;
  try {
    data = await res.json();
  } catch {
    data = null;
  }
  if (!res.ok) {
    // A wrong password on the login form is also a 401, so don't treat that as an expired session.
    if (res.status === 401 && path !== '/login' && unauthorizedHandler) {
      unauthorizedHandler();
    }
    const err = new Error(messageFrom(data, res.status));
    err.status = res.status;
    throw err;
  }
  return data;
}

export const adminApi = {
  login: (username, password) => call('/login', { method: 'POST', body: { username, password } }),
  logout: () => call('/logout', { method: 'POST' }),
  me: () => call('/me'),
  overview: () => call('/overview'),
  enquiries: (params = {}) => call('/enquiries', { query: params }),
  enquiry: (ref) => call(`/enquiries/${encodeURIComponent(ref)}`),
  assign: (ref, body) => call(`/enquiries/${encodeURIComponent(ref)}/assign`, { method: 'POST', body }),
  update: (ref, body) => call(`/enquiries/${encodeURIComponent(ref)}/update`, { method: 'POST', body }),
  setStatus: (ref, status, reason = '') =>
    call(`/enquiries/${encodeURIComponent(ref)}/status`, { method: 'POST', body: { status, reason } }),
  followUp: (ref, note = '') =>
    call(`/enquiries/${encodeURIComponent(ref)}/follow-up`, { method: 'POST', body: { note } }),
  agents: () => call('/agents'),
  catalog: () => call('/catalog'),
  facets: () => call('/catalog'),
  properties: (params = {}) => call('/properties', { query: params }),
  property: (number) => call(`/properties/${encodeURIComponent(number)}`),
  propertyOptions: () => call('/property-options'),
  addProperty: (body) => call('/properties', { method: 'POST', body }),
  history: (limit = 200) => call('/history', { query: { limit } }),
};