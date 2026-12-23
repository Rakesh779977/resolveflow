import type { AppMeta, ResolveCase } from '../types';

const API_BASE = (import.meta.env.VITE_API_URL || 'http://localhost:8000').replace(/\/$/, '');

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: {
      ...(options.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }),
      ...options.headers,
    },
  });
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const payload = await response.json() as { detail?: string };
      message = payload.detail || message;
    } catch { /* response was not JSON */ }
    throw new Error(message);
  }
  return response.json() as Promise<T>;
}

export const api = {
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
