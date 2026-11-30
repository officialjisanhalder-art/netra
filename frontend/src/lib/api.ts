import {
  AnalyticsResponse,
  CandidateReportCard,
  CandidateSummary,
  ChatLanguage,
  Constituency,
  CoverageStatsResponse,
  NetraChatMessage,
  NetraChatResponse,
  NetraSourceInspection,
  Party,
  PromiseAnalyticsResponse,
  PromiseIntelligenceResponse,
  ScanResponse,
} from "./types";

export const API_BASE = process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "";

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    cache: "no-store",
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.error || `Request failed (${res.status})`);
  }
  return data as T;
}

export async function fetchCandidates(params?: {
  q?: string;
  state?: string;
  party?: string;
  constituency_id?: number;
  candidate_type?: string;
  role_category?: string;
  house?: string;
  is_current?: boolean;
  election_year?: number;
  election_type?: string;
  page?: number;
  per_page?: number;
  online?: boolean;
}): Promise<{
  candidates: CandidateSummary[];
  total: number;
  page?: number;
  per_page?: number;
  total_pages?: number;
}> {
  const sp = new URLSearchParams();
  if (params?.q) sp.set("q", params.q);
  if (params?.state) sp.set("state", params.state);
  if (params?.party) sp.set("party", params.party);
  if (params?.constituency_id) sp.set("constituency_id", String(params.constituency_id));
  if (params?.candidate_type) sp.set("candidate_type", params.candidate_type);
  if (params?.role_category) sp.set("role_category", params.role_category);
  if (params?.house) sp.set("house", params.house);
  if (params?.is_current !== undefined) sp.set("is_current", String(params.is_current));
  if (params?.election_year) sp.set("election_year", String(params.election_year));
  if (params?.election_type) sp.set("election_type", params.election_type);
  if (params?.page) sp.set("page", String(params.page));
  if (params?.per_page) sp.set("per_page", String(params.per_page));
  if (params?.online) sp.set("online", "true");
  const qs = sp.toString();
  return requestJson(`/api/candidates${qs ? `?${qs}` : ""}`);
}

export async function fetchCandidate(id: number): Promise<{ candidate: CandidateReportCard }> {
  return requestJson(`/api/candidates/${id}`);
}

export async function compareCandidates(
  a: number,
  b: number
): Promise<{
  candidate_a: CandidateReportCard;
  candidate_b: CandidateReportCard;
  disclaimer: string;
}> {
  return requestJson(`/api/compare?a=${a}&b=${b}`);
}

export async function fetchParties(): Promise<{ parties: Party[] }> {
  return requestJson("/api/parties");
}

export async function fetchConstituencies(): Promise<{ constituencies: Constituency[] }> {
  return requestJson("/api/constituencies");
}

export async function scanPoster(formData: FormData): Promise<ScanResponse> {
  const res = await fetch(`${API_BASE}/api/scan`, {
    method: "POST",
    body: formData,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.error || `Scan failed (${res.status})`);
  }
  return data as ScanResponse;
}

export async function deleteScanImage(scanId: string): Promise<{ deleted: boolean }> {
  return requestJson(`/api/scan/${encodeURIComponent(scanId)}`, { method: "DELETE" });
}

export async function submitMatchFeedback(payload: {
  extracted_text: string;
  suggested_candidate_id?: number | null;
  correct_candidate_name?: string;
  notes?: string;
}) {
  return requestJson("/api/match/feedback", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function fetchAnalytics(): Promise<AnalyticsResponse> {
  return requestJson("/api/analytics");
}

export async function fetchCandidatePromises(id: number): Promise<PromiseIntelligenceResponse> {
  return requestJson(`/api/candidates/${id}/promises`);
}

export async function fetchPromiseAnalytics(): Promise<PromiseAnalyticsResponse> {
  return requestJson("/api/promises/analytics");
}

export async function fetchCoverageStats(): Promise<CoverageStatsResponse> {
  return requestJson("/api/coverage");
}

export async function fetchChatSuggestions(params: {
  candidate_id?: number;
  lang?: ChatLanguage;
}): Promise<{
  primary_candidate: CandidateSummary | null;
  language: ChatLanguage;
  suggested_questions: string[];
}> {
  const sp = new URLSearchParams();
  if (params.candidate_id) sp.set("candidate_id", String(params.candidate_id));
  if (params.lang) sp.set("lang", params.lang);
  return requestJson(`/api/chat/suggestions?${sp.toString()}`);
}

export async function sendChatMessage(payload: {
  query: string;
  candidate_id?: number | null;
  compare_candidate_ids?: number[];
  language?: ChatLanguage;
  session_token?: string;
  consent_to_store?: boolean;
}): Promise<NetraChatResponse> {
  return requestJson("/api/chat/message", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function fetchChatSession(sessionToken: string): Promise<{
  session: Record<string, unknown> | null;
  messages: NetraChatMessage[];
}> {
  return requestJson(`/api/chat/session/${encodeURIComponent(sessionToken)}`);
}

export async function clearChatSession(sessionToken: string): Promise<{ cleared: boolean }> {
  return requestJson(`/api/chat/session/${encodeURIComponent(sessionToken)}`, {
    method: "DELETE",
  });
}

export async function inspectChatSource(
  url: string,
  candidateId?: number | null
): Promise<NetraSourceInspection> {
  const sp = new URLSearchParams({ url });
  if (candidateId) sp.set("candidate_id", String(candidateId));
  return requestJson(`/api/chat/source-inspect?${sp.toString()}`);
}

export async function adminFetch(path: string, adminKey: string, init?: RequestInit) {
  return requestJson(path, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      "X-Admin-Key": adminKey,
      ...(init?.headers || {}),
    },
  });
}

export async function adminUploadImport(adminKey: string, formData: FormData) {
  const res = await fetch(`${API_BASE}/api/admin/import`, {
    method: "POST",
    headers: { "X-Admin-Key": adminKey },
    body: formData,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.error || `Import failed (${res.status})`);
  }
  return data;
}
