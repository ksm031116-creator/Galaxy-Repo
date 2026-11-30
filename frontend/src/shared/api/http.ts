import { apiFetch, jsonInit } from "./client";
import type { Api } from "./types";

function qs(params: Record<string, string | number | boolean | undefined>): string {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== "") sp.set(k, String(v));
  const s = sp.toString();
  return s ? `?${s}` : "";
}

/** 진짜 서버를 부르는 구현. 계약(docs/API_CONTRACT.md)의 주소와 모양을 그대로 따른다. */
export const httpApi: Api = {
  getStatus: () => apiFetch("/api/status"),
  getSession: () => apiFetch("/api/session"),
  listDocuments: (query = {}) => apiFetch(`/api/documents${qs({ ...query })}`),
  getDocument: (id) => apiFetch(`/api/documents/${id}`),
  uploadFiles: (files) => {
    const form = new FormData();
    for (const f of files) form.append("files", f);
    return apiFetch("/api/documents/files", { method: "POST", body: form });
  },
  addUrl: (url) => apiFetch("/api/documents/url", jsonInit("POST", { url })),
  addMemo: (input) => apiFetch("/api/documents/memo", jsonInit("POST", input)),
  updateDocument: (id, patch) => apiFetch(`/api/documents/${id}`, jsonInit("PATCH", patch)),
  deleteDocument: (id) => apiFetch(`/api/documents/${id}`, { method: "DELETE" }),
  reanalyze: (id) => apiFetch(`/api/documents/${id}/reanalyze`, { method: "POST" }),
  retry: (id) => apiFetch(`/api/documents/${id}/retry`, { method: "POST" }),
  originalUrl: (id) => `/api/documents/${id}/original`,
  search: (q, options = {}) => apiFetch(`/api/search${qs({ q, ...options })}`),
  requestAnswer: (question) => apiFetch("/api/answers", jsonInit("POST", { question })),
  getJob: (id) => apiFetch(`/api/jobs/${id}`),
  listCategories: () => apiFetch("/api/categories"),
  setup: (input) => apiFetch("/api/setup", jsonInit("POST", input)),
  register: (input) => apiFetch("/api/auth/register", jsonInit("POST", input)),
  login: (input) => apiFetch("/api/auth/login", jsonInit("POST", input)),
  logout: () => apiFetch("/api/auth/logout", { method: "POST" }),
  listAccounts: () => apiFetch("/api/admin/accounts"),
  approveAccount: (id) => apiFetch(`/api/admin/accounts/${id}/approve`, { method: "POST" }),
  rejectAccount: (id) => apiFetch(`/api/admin/accounts/${id}/reject`, { method: "POST" }),
  listAudit: (query = {}) => apiFetch(`/api/audit${qs({ ...query })}`),
  listTrash: () => apiFetch("/api/trash"),
  restoreTrash: (id) => apiFetch(`/api/trash/${id}/restore`, { method: "POST" }),
  purgeTrash: (id) => apiFetch(`/api/trash/${id}`, { method: "DELETE" }),
};
