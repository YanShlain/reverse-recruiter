import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api, type JobRow, type SearchFilters } from "../api/client";
import { DetailsPanel } from "../components/DetailsPanel";
import { JobTable } from "../components/JobTable";
import { openJobUrls } from "../utils/applyBatch";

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
  const [maxPages, setMaxPages] = useState("1");
  const [useLlm, setUseLlm] = useState(false);
  const [rows, setRows] = useState<JobRow[]>([]);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [selectedJob, setSelectedJob] = useState<JobRow | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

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

  const runSearch = async () => {
    setLoading(true);
    setError(null);
    try {
      await api.ensureSession();
      const result = await api.search({
        ...filters,
        use_llm: useLlm,
      });
      setRows(result);
      setSelected(new Set());
    } catch (e) {
      setError(e instanceof Error ? e.message : "Search failed");
    } finally {
      setLoading(false);
    }
  };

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
    <div className="page split">
      <div className="main-pane">
        <h1>Search</h1>
        {error && <div className="error">{error}</div>}
        {saveMutation.isError && <div className="error">{saveMutation.error.message}</div>}
        {saveMutation.isSuccess && <div data-testid="save-search-success">Saved</div>}
        <div className="toolbar">
          <input
            data-testid="search-keywords"
            placeholder="Keywords"
            value={keywords}
            onChange={(e) => setKeywords(e.target.value)}
          />
          <input
            data-testid="search-location"
            placeholder="Location"
            value={location}
            onChange={(e) => setLocation(e.target.value)}
          />
          <label>
            Max age (days)
            <input
              data-testid="max-days"
              type="number"
              min={1}
              max={365}
              value={maxDays}
              onChange={(e) => setMaxDays(e.target.value)}
            />
          </label>
          <label>
            Min match score
            <input
              data-testid="min-score"
              type="number"
              min={0}
              max={100}
              value={minScore}
              onChange={(e) => setMinScore(e.target.value)}
            />
          </label>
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
          <label>
            Pages
            <input
              data-testid="max-pages"
              type="number"
              min={1}
              max={5}
              value={maxPages}
              onChange={(e) => setMaxPages(e.target.value)}
            />
          </label>
          <label>
            <input
              type="checkbox"
              checked={useLlm || settingsQuery.data?.use_llm_scoring}
              onChange={(e) => setUseLlm(e.target.checked)}
            />
            LLM scoring
          </label>
          <button data-testid="search-button" onClick={runSearch} disabled={loading}>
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
        {savedQuery.data && savedQuery.data.length > 0 && (
          <div className="saved-list">
            Saved:{" "}
            {savedQuery.data.map((s) => (
              <button
                key={s.id}
                onClick={async () => {
                  setLoading(true);
                  try {
                    const result = await api.runSaved(s.id, useLlm);
                    setRows(result);
                  } catch (e) {
                    setError(e instanceof Error ? e.message : "Run failed");
                  } finally {
                    setLoading(false);
                  }
                }}
              >
                {s.name}
              </button>
            ))}
          </div>
        )}
        <div data-testid="results-table">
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
      />
    </div>
  );
}
