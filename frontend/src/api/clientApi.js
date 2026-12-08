import { request } from './http.js';

const BASE = '/api/client';
const auth = (token) => ({ 'X-Client-Session': token });

export const clientApi = {
  start: (name, phone) => request(`${BASE}/sessions`, { method: 'POST', body: { name, phone } }),
  answer: (token, body) => request(`${BASE}/answer`, { method: 'POST', body, headers: auth(token) }),
  comments: (token, text) =>
    request(`${BASE}/comments`, { method: 'POST', body: { text }, headers: auth(token) }),
  recommendations: (token) =>
    request(`${BASE}/recommendations`, { method: 'POST', headers: auth(token) }),
};