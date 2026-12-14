import {
  createContext,
  useContext,
  useEffect,
  useRef,
  useState,
  type Dispatch,
  type ReactNode,
  type SetStateAction,
} from "react";
import { api, type JobRow, type SearchFilters, type SearchProgress } from "../api/client";
import { publishedAgeMinutes } from "../components/JobTable";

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

type Setter<T> = Dispatch<SetStateAction<T>>;

export interface SearchState {
  keywords: string;
  setKeywords: Setter<string>;
  location: string;
  setLocation: Setter<string>;
  maxDays: string;
  setMaxDays: Setter<string>;
  minScore: string;
  setMinScore: Setter<string>;
  onsite: boolean;
  setOnsite: Setter<boolean>;
  hybrid: boolean;
  setHybrid: Setter<boolean>;
  maxPages: string;
  setMaxPages: Setter<string>;
  rows: JobRow[];
  setRows: Setter<JobRow[]>;
  error: string | null;
  setError: Setter<string | null>;
  warnings: string[];
  loading: boolean;
  progress: SearchProgress | null;
  elapsedMs: number | null;
  /** True when the user pressed Stop on the last search. */
  stopped: boolean;
  runSearch: () => Promise<void>;
  stopSearch: () => void;
}

const SearchContext = createContext<SearchState | null>(null);

/**
 * Holds the search form, the results and a running search above the routes, so switching to
 * the Pipeline page and back keeps them, and a running search goes on in the background.
 */
export function SearchProvider({ children }: { children: ReactNode }) {
  const [keywords, setKeywords] = useState(DEFAULT_KEYWORDS);
  const [location, setLocation] = useState(DEFAULT_LOCATION);
  const [maxDays, setMaxDays] = useState("7");
  const [minScore, setMinScore] = useState("60");
  const [onsite, setOnsite] = useState(true);
  const [hybrid, setHybrid] = useState(true);
  const [maxPages, setMaxPages] = useState("3");
  const [rows, setRows] = useState<JobRow[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [warnings, setWarnings] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);
  const [progress, setProgress] = useState<SearchProgress | null>(null);
  const [elapsedMs, setElapsedMs] = useState<number | null>(null);
  const [stopped, setStopped] = useState(false);
  const abortRef = useRef<AbortController | null>(null);

  // Closing the app stops a running search, so the backend does not keep fetching for nobody.
  useEffect(() => () => abortRef.current?.abort(), []);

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

  /** Rows appear chunk by chunk while the backend fetches jobs; the table stays sorted. */
  const runSearch = async () => {
    const filters: SearchFilters = {
      keywords,
      location: location || null,
      max_days_old: numOrNull(maxDays),
      min_match_score: numOrNull(minScore),
      work_type: [...(onsite ? (["on-site"] as const) : []), ...(hybrid ? (["hybrid"] as const) : [])],
      max_pages: numOrNull(maxPages) ?? 1,
    };
    const ctrl = new AbortController();
    abortRef.current = ctrl;
    setLoading(true);
    setStopped(false);
    setError(null);
    setWarnings([]);
    setProgress(null);
    setRows([]);
    try {
      await api.ensureSession(ctrl.signal);
      await api.searchStream(
        { ...filters },
        (jobs, p, w) => {
          if (w) setWarnings(w);
          setProgress(p);
          if (jobs.length) setRows((prev) => sortRows([...prev, ...jobs]));
        },
        ctrl.signal
      );
    } catch (e) {
      // Stopped by the user: not an error, and the jobs already shown stay.
      if (ctrl.signal.aborted) setStopped(true);
      else setError(e instanceof Error ? e.message : "Search failed");
    } finally {
      if (abortRef.current === ctrl) abortRef.current = null;
      setLoading(false);
    }
  };

  /** Closes the search request; the backend then stops fetching jobs from LinkedIn. */
  const stopSearch = () => abortRef.current?.abort();

  const value: SearchState = {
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
  };
  return <SearchContext.Provider value={value}>{children}</SearchContext.Provider>;
}

export function useSearch(): SearchState {
  const s = useContext(SearchContext);
  if (!s) throw new Error("useSearch must be used inside <SearchProvider>");
  return s;
}
