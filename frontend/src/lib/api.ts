import type { AppMeta, ResolveCase } from '../types';

const API_BASE = (import.meta.env.VITE_API_URL || 'http://localhost:8000').replace(/\/$/, '');
let csrfToken = '';

export interface AuthUser { id: string; name: string; email: string }
export interface AuthResult { user: AuthUser; csrf_token: string }

export function setCsrfToken(value: string) { csrfToken = value; }

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const method = (options.method || 'GET').toUpperCase();
  const headers: Record<string, string> = {
    ...(options.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }),
    ...(options.headers as Record<string, string> || {}),
  };
  if (!['GET', 'HEAD', 'OPTIONS'].includes(method) && csrfToken) headers['X-CSRF-Token'] = csrfToken;
  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    credentials: 'include',
    headers,
  });
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const payload = await response.json() as { detail?: string };
      message = payload.detail || message;
    } catch { /* response was not JSON */ }
    throw new Error(message);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export const api = {
  register: (body: { name: string; email: string; password: string }) =>
    request<AuthResult>('/auth/register', { method: 'POST', body: JSON.stringify(body) }),
  login: (body: { email: string; password: string }) =>
    request<AuthResult>('/auth/login', { method: 'POST', body: JSON.stringify(body) }),
  me: () => request<AuthResult>('/auth/me'),
  logout: () => request<void>('/auth/logout', { method: 'POST' }),
  health: () => request<{ status: string; database: string; mode: string }>('/api/health'),
  meta: () => request<AppMeta>('/api/meta'),
  listCases: () => request<ResolveCase[]>('/api/cases'),
  getCase: (id: string) => request<ResolveCase>(`/api/cases/${id}`),
  createCase: (body: { title: string; category: string; description: string; requested_outcome: string }) =>
    request<ResolveCase>('/api/cases', { method: 'POST', body: JSON.stringify(body) }),
  seedDemo: () => request<ResolveCase>('/api/demo/seed', { method: 'POST' }),
  upload: (id: string, file: File) => {
    const body = new FormData();
    body.append('file', file);
    return request<{ document: { id: string; filename: string; char_count: number; chunks: number } }>(`/api/cases/${id}/documents`, { method: 'POST', body });
  },
  analyze: (id: string) => request<ResolveCase>(`/api/cases/${id}/analyze`, { method: 'POST' }),
  approve: (id: string, decision: 'approve' | 'request_changes' | 'reject', note = '') =>
    request<ResolveCase>(`/api/cases/${id}/approval`, { method: 'POST', body: JSON.stringify({ decision, note }) }),
};
