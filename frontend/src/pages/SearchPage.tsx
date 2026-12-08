import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { api, type JobRow, type SearchFilters, type SearchProgress } from "../api/client";
import { DetailsPanel } from "../components/DetailsPanel";
import { JobTable, publishedAgeMinutes } from "../components/JobTable";
import { openJobUrls } from "../utils/applyBatch";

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
const DEFAULT_LOCATION = "Tel Aviv District, Israel";

export function SearchPage() {
  const qc = useQueryClient();
  const [keywords, setKeywords] = useState(DEFAULT_KEYWORDS);
  const [location, setLocation] = useState(DEFAULT_LOCATION);
  const [maxDays, setMaxDays] = useState("7");
  const [minScore, setMinScore] = useState("60");
  const [onsite, setOnsite] = useState(true);
  const [hybrid, setHybrid] = useState(true);
  const [maxPages, setMaxPages] = useState("3");
  const [useLlm, setUseLlm] = useState(false);
  const [rows, setRows] = useState<JobRow[]>([]);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [selectedJob, setSelectedJob] = useState<JobRow | null>(null);
  const [error, setError] = useState<string | null>(null);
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

  const savedQuery = useQuery({
    queryKey: ["saved"],
    queryFn: api.listSaved,
  });

  const settingsQuery = useQuery({
    queryKey: ["settings"],
    queryFn: api.getSettings,
  });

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
    start: (onChunk: (jobs: JobRow[], p: SearchProgress) => void) => Promise<void>,
    failure: string
  ) => {
    setLoading(true);
    setError(null);
    setProgress(null);
    setRows([]);
    setSelected(new Set());
    try {
      await start((jobs, p) => {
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
      await api.searchStream({ ...filters, use_llm: useLlm }, onChunk);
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

  const saveMutation = useMutation({
    mutationFn: () =>
      api.saveSearch(keywords, { ...filters }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["saved"] }),
  });

  const handlePositionClick = async (job: JobRow) => {
    setSelectedJob(job);
    try {
      const full = await api.getJob(job.job_id);
      setSelectedJob(full);
    } catch {
      setSelectedJob(job);
    }
  };

  return (
    <div className={selectedJob ? "page split with-details" : "page split"}>
      <div className="main-pane">
        <div className="page-header">
          <h1>Search</h1>
          <div className="search-status">
            {elapsedMs !== null && (
              <div data-testid="search-elapsed" className={loading ? "running" : ""}>
                {loading ? "Searching… " : "Search took "}
                {(elapsedMs / 1000).toFixed(1)}s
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
        {saveMutation.isError && <div className="error">{saveMutation.error.message}</div>}
        {saveMutation.isSuccess && <div data-testid="save-search-success">Saved</div>}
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
            <div className="field">
              <span>Scoring</span>
              <div className="checks">
                <label>
                  <input
                    type="checkbox"
                    checked={useLlm || !!settingsQuery.data?.use_llm_scoring}
                    onChange={(e) => setUseLlm(e.target.checked)}
                  />
                  LLM scoring
                </label>
              </div>
            </div>
            <div className="actions">
              <button data-testid="search-button" className="primary" onClick={runSearch} disabled={loading}>
                {loading ? "Searching…" : "Search"}
              </button>
              <button data-testid="save-search-button" onClick={() => saveMutation.mutate()} disabled={saveMutation.isPending}>Save search</button>
              <button
                disabled={selected.size === 0}
                onClick={() => applyMutation.mutate()}
              >
                Apply ({selected.size})
              </button>
            </div>
          </div>
        </div>
        {savedQuery.data && savedQuery.data.length > 0 && (
          <div className="saved-list">
            Saved:{" "}
            {savedQuery.data.map((s) => (
              <button
                key={s.id}
                disabled={loading}
                onClick={() =>
                  runStreamed((onChunk) => api.runSavedStream(s.id, useLlm, onChunk), "Run failed")
                }
              >
                {s.name}
              </button>
            ))}
          </div>
        )}
        <div data-testid="results-table" className="table-scroll">
          <JobTable
            rows={rows}
            selected={selected}
            onSelect={setSelected}
            onPositionClick={handlePositionClick}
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
