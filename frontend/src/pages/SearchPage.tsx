import { useEffect, useState } from "react";
import { api, type JobRow } from "../api/client";
import { DetailsPanel } from "../components/DetailsPanel";
import { JobTable } from "../components/JobTable";
import { useSearch } from "../state/SearchContext";

/** 83_400 ms -> "01:23"; past an hour the minutes keep counting ("75:02"). */
function formatDuration(ms: number): string {
  const total = Math.floor(ms / 1000);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${pad(Math.floor(total / 60))}:${pad(total % 60)}`;
}

/** A rejected position never shows in the search results. */
const REJECTED = "rejected";

export function SearchPage() {
  // The form, results and a running search live in SearchProvider, so they survive a tab switch.
  const {
    keywords,
    setKeywords,
    location,
    setLocation,
    maxDays,
    setMaxDays,
    minScore,
    setMinScore,
    onsite,
    setOnsite,
    hybrid,
    setHybrid,
    maxPages,
    setMaxPages,
    rows,
    setRows,
    error,
    setError,
    warnings,
    loading,
    progress,
    elapsedMs,
    stopped,
    runSearch,
    stopSearch,
  } = useSearch();
  const [selectedJob, setSelectedJob] = useState<JobRow | null>(null);

  // Back from the Pipeline page: bring kept rows in step with stages changed there.
  useEffect(() => {
    if (rows.length === 0) return;
    let cancelled = false;
    api
      .listPipeline()
      .then((staged) => {
        if (cancelled) return;
        const stages = new Map(staged.map((j) => [j.job_id, j.progress_stage ?? null]));
        setRows((prev) =>
          prev
            .map((r) => ({ ...r, progress_stage: stages.get(r.job_id) ?? null }))
            .filter((r) => r.progress_stage !== REJECTED)
        );
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
    // Once per visit to the page; rows that arrive later come from the backend up to date.
  }, []);

  const dropRows = (gone: (r: JobRow) => boolean) => {
    setRows((prev) => prev.filter((r) => !gone(r)));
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

  const openDetails = async (job: JobRow) => {
    setSelectedJob(job);
    try {
      const full = await api.getJob(job.job_id);
      // Ignore a late response if the panel was closed or switched meanwhile.
      setSelectedJob((prev) => (prev && prev.job_id === job.job_id ? full : prev));
      // Keep the row in step with a Status changed in the details panel; Rejected leaves the results.
      setRows((prev) =>
        full.progress_stage === REJECTED
          ? prev.filter((r) => r.job_id !== full.job_id)
          : prev.map((r) =>
              r.job_id === full.job_id ? { ...r, progress_stage: full.progress_stage ?? null } : r
            )
      );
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
                {loading ? "Searching… " : stopped ? "Search stopped after " : "Search took "}
                {formatDuration(elapsedMs)}
              </div>
            )}
            {loading && progress && (
              <div data-testid="search-progress">
                Checked {progress.processed} of {progress.total} jobs · {rows.length} shown
              </div>
            )}
            {stopped && !loading && (
              <div data-testid="search-stopped">
                {progress
                  ? `Stopped after checking ${progress.processed} of ${progress.total} jobs`
                  : "Stopped before LinkedIn returned any jobs"}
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
              {loading && (
                <button
                  data-testid="stop-button"
                  className="danger"
                  onClick={stopSearch}
                  title="Stop fetching jobs; the results found so far stay"
                >
                  Stop
                </button>
              )}
            </div>
          </div>
        </div>
        <div data-testid="results-table" className="table-area">
          <JobTable
            rows={rows}
            onStatusClick={openDetails}
            onExcludeCompany={excludeCompany}
            onExcludePosition={excludePosition}
          />
        </div>
      </div>
      <DetailsPanel
        job={selectedJob}
        onUpdated={() => selectedJob && openDetails(selectedJob)}
        onClose={() => setSelectedJob(null)}
      />
    </div>
  );
}
