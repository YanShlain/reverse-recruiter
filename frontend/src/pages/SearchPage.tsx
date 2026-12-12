import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { api, type JobRow, type SearchFilters, type SearchProgress } from "../api/client";
import { DetailsPanel } from "../components/DetailsPanel";
import { JobTable, publishedAgeMinutes } from "../components/JobTable";
import { openJobUrls } from "../utils/applyBatch";

/** 83_400 ms -> "01:23"; past an hour the minutes keep counting ("75:02"). */
function formatDuration(ms: number): string {
  const total = Math.floor(ms / 1000);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${pad(Math.floor(total / 60))}:${pad(total % 60)}`;
}

/** Whole days, as the backend counts them ("5 hours ago" is 0). */
function ageDays(row: JobRow): number | null {
  const m = publishedAgeMinutes(row.published);
  return m === null ? null : Math.floor(m / 1440);
}

/** Same order as the backend: newest first (unknown age last), then best match. */
function sortRows(rows: JobRow[]): JobRow[] {
  return [...rows].sort((a, b) => {
    const da = ageDays(a);
    const db = ageDays(b);
    if ((da === null) !== (db === null)) return da === null ? 1 : -1;
    if (da !== db) return (da ?? 0) - (db ?? 0);
    return (b.match_score ?? 0) - (a.match_score ?? 0);
  });
}

const DEFAULT_KEYWORDS =
  '("Software Engineer" OR "AI Engineer" OR "Staff Engineer" OR "Tech Lead" OR "Backend" OR ' +
  '"Developer" OR "Team Lead" OR "Team Leader" OR "Software Engineering Manager" OR ' +
  '"SW Engineer" OR "Full Stack Engineer" OR "Back End Developer") ' +
  "NOT (Researcher OR PhD OR Intern)";
const DEFAULT_LOCATION = "Central District, Israel";

export function SearchPage() {
  const qc = useQueryClient();
  const [keywords, setKeywords] = useState(DEFAULT_KEYWORDS);
  const [location, setLocation] = useState(DEFAULT_LOCATION);
  const [maxDays, setMaxDays] = useState("7");
  const [minScore, setMinScore] = useState("60");
  const [onsite, setOnsite] = useState(true);
  const [hybrid, setHybrid] = useState(true);
  const [maxPages, setMaxPages] = useState("3");
  const [rows, setRows] = useState<JobRow[]>([]);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [selectedJob, setSelectedJob] = useState<JobRow | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [warnings, setWarnings] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);
  const [progress, setProgress] = useState<SearchProgress | null>(null);
  const [elapsedMs, setElapsedMs] = useState<number | null>(null);

  // Ticks while a search runs; keeps the final duration on screen afterwards.
  useEffect(() => {
    if (!loading) return;
    const t0 = performance.now();
    setElapsedMs(0);
    const id = window.setInterval(() => setElapsedMs(performance.now() - t0), 100);
    return () => {
      window.clearInterval(id);
      setElapsedMs(performance.now() - t0);
    };
  }, [loading]);

  // Fill the form once with the last search; defaults stay if there is none or the call fails.
  useEffect(() => {
    let cancelled = false;
    api
      .getLastSearch()
      .then((last) => {
        if (cancelled || !last) return;
        setKeywords(last.keywords);
        setLocation(last.location ?? "");
        setMaxDays(last.max_days_old?.toString() ?? "");
        setMinScore(last.min_match_score?.toString() ?? "");
        setMaxPages(String(last.max_pages));
        setOnsite(last.work_type.includes("on-site"));
        setHybrid(last.work_type.includes("hybrid"));
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, []);

  const numOrNull = (v: string) => (v.trim() === "" ? null : Number(v));
  const filters: SearchFilters = {
    keywords,
    location: location || null,
    max_days_old: numOrNull(maxDays),
    min_match_score: numOrNull(minScore),
    work_type: [...(onsite ? (["on-site"] as const) : []), ...(hybrid ? (["hybrid"] as const) : [])],
    max_pages: numOrNull(maxPages) ?? 1,
  };

  /** Rows appear chunk by chunk while the backend fetches jobs; the table stays sorted. */
  const runStreamed = async (
    start: (
      onChunk: (jobs: JobRow[], p: SearchProgress, warnings?: string[]) => void
    ) => Promise<void>,
    failure: string
  ) => {
    setLoading(true);
    setError(null);
    setWarnings([]);
    setProgress(null);
    setRows([]);
    setSelected(new Set());
    try {
      await start((jobs, p, w) => {
        if (w) setWarnings(w);
        setProgress(p);
        if (jobs.length) setRows((prev) => sortRows([...prev, ...jobs]));
      });
    } catch (e) {
      setError(e instanceof Error ? e.message : failure);
    } finally {
      setLoading(false);
    }
  };

  const runSearch = () =>
    runStreamed(async (onChunk) => {
      await api.ensureSession();
      await api.searchStream({ ...filters }, onChunk);
    }, "Search failed");

  const applyMutation = useMutation({
    mutationFn: async () => {
      const ids = [...selected];
      const res = await api.apply(ids);
      const urls = res.jobs.filter((j) => !j.dimmed).map((j) => j.url);
      await openJobUrls(urls, async (remaining) =>
        window.confirm(`${remaining} tabs remaining. Open next batch of 5?`)
      );
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["pipeline"] });
      runSearch();
    },
  });

  const dropRows = (gone: (r: JobRow) => boolean) => {
    const removed = new Set(rows.filter(gone).map((r) => r.job_id));
    setRows((prev) => prev.filter((r) => !gone(r)));
    setSelected((prev) => new Set([...prev].filter((id) => !removed.has(id))));
  };

  const excludeCompany = async (row: JobRow) => {
    try {
      await api.excludeCompany(row.company);
      const key = row.company.trim().toLowerCase();
      dropRows((r) => r.company.trim().toLowerCase() === key);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not exclude company");
    }
  };

  const excludePosition = async (row: JobRow) => {
    try {
      await api.excludePosition({ position_id: row.job_id, company: row.company, position: row.position });
      dropRows((r) => r.job_id === row.job_id);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not exclude position");
    }
  };

  const handlePositionClick = async (job: JobRow) => {
    setSelectedJob(job);
    try {
      const full = await api.getJob(job.job_id);
      // Ignore a late response if the panel was closed or switched meanwhile.
      setSelectedJob((prev) => (prev && prev.job_id === job.job_id ? full : prev));
    } catch {
      setSelectedJob((prev) => (prev && prev.job_id === job.job_id ? job : prev));
    }
  };

  return (
    <div className={selectedJob ? "page split with-details" : "page split"}>
      <div className="main-pane fill">
        <div className="page-header">
          <h1>Search</h1>
          <div className="search-status">
            {elapsedMs !== null && (
              <div data-testid="search-elapsed" className={loading ? "running" : ""}>
                {loading ? "Searching… " : "Search took "}
                {formatDuration(elapsedMs)}
              </div>
            )}
            {loading && progress && (
              <div data-testid="search-progress">
                Checked {progress.processed} of {progress.total} jobs · {rows.length} shown
              </div>
            )}
            {elapsedMs !== null && !loading && (
              <div data-testid="results-count">Total results: {rows.length}</div>
            )}
          </div>
        </div>
        {error && <div className="error">{error}</div>}
        {warnings.map((w) => (
          <div key={w} className="warning" role="status" data-testid="search-warning">
            {w}
          </div>
        ))}
        <div className="search-form">
          <div className="form-row text-row">
            <label className="field">
              <span>Keywords</span>
              <input
                data-testid="search-keywords"
                placeholder="Keywords"
                value={keywords}
                onChange={(e) => setKeywords(e.target.value)}
              />
            </label>
            <label className="field">
              <span>Location</span>
              <input
                data-testid="search-location"
                placeholder="Location"
                value={location}
                onChange={(e) => setLocation(e.target.value)}
              />
            </label>
          </div>
          <div className="form-row">
            <label className="field">
              <span>Max age (days)</span>
              <input
                data-testid="max-days"
                type="number"
                min={1}
                max={365}
                value={maxDays}
                onChange={(e) => setMaxDays(e.target.value)}
              />
            </label>
            <label className="field">
              <span>Min match score</span>
              <input
                data-testid="min-score"
                type="number"
                min={0}
                max={100}
                value={minScore}
                onChange={(e) => setMinScore(e.target.value)}
              />
            </label>
            <label className="field">
              <span>Pages</span>
              <input
                data-testid="max-pages"
                type="number"
                min={1}
                max={5}
                value={maxPages}
                onChange={(e) => setMaxPages(e.target.value)}
              />
            </label>
            <div className="field">
              <span>Work type</span>
              <div className="checks">
                <label>
                  <input
                    data-testid="work-onsite"
                    type="checkbox"
                    checked={onsite}
                    onChange={(e) => setOnsite(e.target.checked)}
                  />
                  On-site
                </label>
                <label>
                  <input
                    data-testid="work-hybrid"
                    type="checkbox"
                    checked={hybrid}
                    onChange={(e) => setHybrid(e.target.checked)}
                  />
                  Hybrid
                </label>
              </div>
            </div>
            <div className="actions">
              <button data-testid="search-button" className="primary" onClick={runSearch} disabled={loading}>
                {loading ? "Searching…" : "Search"}
              </button>
              <button
                disabled={selected.size === 0}
                onClick={() => applyMutation.mutate()}
              >
                Apply ({selected.size})
              </button>
            </div>
          </div>
        </div>
        <div data-testid="results-table" className="table-area">
          <JobTable
            rows={rows}
            selected={selected}
            onSelect={setSelected}
            onPositionClick={handlePositionClick}
            onExcludeCompany={excludeCompany}
            onExcludePosition={excludePosition}
          />
        </div>
      </div>
      <DetailsPanel
        job={selectedJob}
        onUpdated={() => selectedJob && handlePositionClick(selectedJob)}
        onClose={() => setSelectedJob(null)}
      />
    </div>
  );
}
