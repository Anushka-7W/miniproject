const BASE = import.meta.env.VITE_API_BASE || '';

async function call(path, { method = 'GET', body, token } = {}) {
  const headers = { 'Content-Type': 'application/json' };
  if (token) headers['X-Client-Session'] = token;
  const res = await fetch(`${BASE}/api/client${path}`, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  let data = null;
  try {
    data = await res.json();
  } catch {
    data = null;
  }
  if (!res.ok) {
    const d = data && data.detail;
    const msg =
      typeof d === 'string' ? d
        : Array.isArray(d) ? d.map((x) => String(x.msg || '').replace(/^Value error, /, '')).join('; ')
          : `Request failed (${res.status})`;
    const err = new Error(msg);
    err.status = res.status;
    throw err;
  }
  return data;
}

export const clientApi = {
  start: (name, phone) => call('/sessions', { method: 'POST', body: { name, phone } }),
  question: (token) => call('/question', { token }),
  answer: (token, body) => call('/answer', { method: 'POST', body, token }),
  comments: (token, text) => call('/comments', { method: 'POST', body: { text }, token }),
  recommendations: (token) => call('/recommendations', { method: 'POST', token }),
  assignment: (token) => call('/assignment', { token }),
  state: (token) => call('/state', { token }),
};