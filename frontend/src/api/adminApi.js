import { ApiError, request } from './http.js';

const BASE = '/api/admin';
const CSRF = { 'X-Requested-With': 'admin-dashboard' };

let onUnauthorized = () => {};
export function setUnauthorizedHandler(fn) {
  onUnauthorized = fn;
}

async function call(path, opts = {}, { quiet401 = false } = {}) {
  try {
    return await request(BASE + path, { ...opts, headers: { ...CSRF, ...(opts.headers || {}) } });
  } catch (e) {
    if (e instanceof ApiError && e.status === 401 && !quiet401) onUnauthorized();
    throw e;
  }
}

function qs(params) {
  const p = new URLSearchParams();
  Object.entries(params || {}).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== '') p.set(k, v);
  });
  const s = p.toString();
  return s ? `?${s}` : '';
}

export const adminApi = {
  login: (username, password) =>
    call('/login', { method: 'POST', body: { username, password } }, { quiet401: true }),
  me: () => call('/me', {}, { quiet401: true }),
  logout: () => call('/logout', { method: 'POST' }),
  overview: () => call('/overview'),
  enquiries: (params) => call(`/enquiries${qs(params)}`),
  enquiry: (ref) => call(`/enquiries/${encodeURIComponent(ref)}`),
  assign: (ref, body) =>
    call(`/enquiries/${encodeURIComponent(ref)}/assign`, { method: 'POST', body }),
  update: (ref, body) =>
    call(`/enquiries/${encodeURIComponent(ref)}/update`, { method: 'POST', body }),
  agents: () => call('/agents'),
  facets: () => call('/properties/facets'),
  properties: (params) => call(`/properties${qs(params)}`),
  property: (number) => call(`/properties/${encodeURIComponent(number)}`),
};