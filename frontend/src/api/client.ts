/** All UI traffic goes to the Python backend; never call LinkedIn MCP from the browser. */
const BASE = import.meta.env.VITE_API_URL || "http://localhost:8000/api/v1";

async function errorFrom(res: Response): Promise<Error> {
  const err = await res.json().catch(() => ({ message: res.statusText }));
  const d = err.detail;
  const listMsg = Array.isArray(d)
    ? d.map((e: { loc?: unknown[]; msg?: string }) => `${(e.loc ?? []).slice(1).join(".")}: ${e.msg ?? ""}`).join("; ")
    : "";
  return new Error(err.message || d?.message || listMsg || "Request failed");
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...init?.headers },
  });
  if (!res.ok) throw await errorFrom(res);
  return res.json() as Promise<T>;
}

/** Progress of a streamed search: jobs fetched so far out of all LinkedIn returned. */
export interface SearchProgress {
  processed: number;
  total: number;
}

type OnChunk = (jobs: JobRow[], progress: SearchProgress, warnings?: string[]) => void;

type SearchEvent =
  | { type: "start"; total: number; warnings?: string[] }
  | { type: "chunk"; jobs: JobRow[]; processed: number; total: number }
  | { type: "done"; total: number }
  | { type: "error"; error: string; message: string };

/**
 * Run a search that streams NDJSON. `onChunk` gets each batch of matching jobs (and,
 * with the first call, any warnings about how LinkedIn ran the search) as
 * soon as the backend has fetched it. Resolves when the search is done; rejects on
 * an HTTP error or an error event (chunks already received stay valid).
 * Aborting `signal` stops the search: the connection closes and the backend stops
 * fetching jobs. The promise then rejects with an AbortError.
 */
async function streamSearch(
  path: string,
  body: Record<string, unknown> | undefined,
  onChunk: OnChunk,
  signal?: AbortSignal
): Promise<void> {
  const res = await fetch(`${BASE}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "application/x-ndjson" },
    body: body ? JSON.stringify(body) : undefined,
    signal,
  });
  if (!res.ok) throw await errorFrom(res);
  if (!res.body) throw new Error("Search returned no data");
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  let done = false;
  const handle = (line: string) => {
    if (!line.trim()) return;
    const event = JSON.parse(line) as SearchEvent;
    if (event.type === "start") onChunk([], { processed: 0, total: event.total }, event.warnings);
    else if (event.type === "chunk") onChunk(event.jobs, { processed: event.processed, total: event.total });
    else if (event.type === "error") throw new Error(event.message || "Search failed");
    else if (event.type === "done") done = true;
  };
  for (;;) {
    const { value, done: eof } = await reader.read();
    if (eof) break;
    buffer += value;
    const lines = buffer.split("\n");
    buffer = lines.pop() ?? "";
    lines.forEach(handle);
  }
  handle(buffer);
  if (!done) throw new Error("Search was interrupted before it finished");
}

export interface JobRow {
  job_id: string;
  company: string;
  position: string;
  published: string;
  applicant_count?: string | null;
  company_size?: string | null;
  employees_on_linkedin?: number | null;
  headcount_growth_pct?: number | null;
  fast_growing?: boolean;
  match_score?: number | null;
  location: string;
  work_type: string;
  salary?: string | null;
  url: string;
  lifecycle_status?: string | null;
  progress_stage?: string | null;
  already_applied?: boolean | null;
  top_applicant?: boolean | null;
  dimmed?: boolean;
}

export interface SearchFilters {
  keywords: string;
  location: string | null;
  max_days_old: number | null;
  min_match_score: number | null;
  work_type: ("on-site" | "hybrid")[];
  max_pages: number;
}

export interface PipelineJob extends JobRow {
  submitted_at?: string | null;
  interviews?: InterviewEvent[];
  description?: string;
}

export interface InterviewEvent {
  id: string;
  datetime: string;
  with_whom: string;
  interview_type: string;
  notes: string;
}

export interface LastSearch extends SearchFilters {
  job_type: string | null;
  experience_level: string | null;
  easy_apply: boolean;
  sort_by: string | null;
}

export interface ProfileSnapshot {
  headline: string;
  location: string;
  skills: string[];
  experience_titles: string[];
  preferred_work_types: string[];
  raw: Record<string, unknown>;
}

export const api = {
  health: () => request<{ status: string }>("/health"),
  ensureSession: (signal?: AbortSignal) =>
    request<ProfileSnapshot>("/session/ensure", { method: "POST", signal }),
  search: (body: Record<string, unknown>) =>
    request<JobRow[]>("/search", { method: "POST", body: JSON.stringify(body) }),
  searchStream: (body: Record<string, unknown>, onChunk: OnChunk, signal?: AbortSignal) =>
    streamSearch("/search/", body, onChunk, signal),
  getLastSearch: () => request<LastSearch | null>("/search/last"),
  excludeCompany: (company: string) =>
    request<{ company: string; created: boolean }>("/exclusions/companies", {
      method: "POST",
      body: JSON.stringify({ company }),
    }),
  excludePosition: (body: { position_id: string; company: string; position: string }) =>
    request<{ position_id: string; created: boolean }>("/exclusions/positions", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  apply: (jobIds: string[]) =>
    request<{ jobs: { job_id: string; url: string; dimmed?: boolean }[] }>("/apply", {
      method: "POST",
      body: JSON.stringify({ job_ids: jobIds }),
    }),
  listPipeline: (lifecycle?: string, includeRejected = false) => {
    const params = new URLSearchParams();
    if (lifecycle) params.set("lifecycle", lifecycle);
    if (includeRejected) params.set("include_rejected", "true");
    const q = params.toString();
    return request<PipelineJob[]>(`/pipeline${q ? `?${q}` : ""}`);
  },
  confirm: (jobIds: string[], action: "applied" | "skipped") =>
    request<PipelineJob[]>("/pipeline/confirm", {
      method: "POST",
      body: JSON.stringify({ job_ids: jobIds, action }),
    }),
  getJob: (jobId: string) => request<PipelineJob>(`/pipeline/${jobId}`),
  updateJob: (jobId: string, patch: Record<string, unknown>) =>
    request<PipelineJob>(`/pipeline/${jobId}`, {
      method: "PATCH",
      body: JSON.stringify(patch),
    }),
  addInterview: (jobId: string, body: Record<string, unknown>) =>
    request<PipelineJob>(`/pipeline/${jobId}/interviews`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
};
