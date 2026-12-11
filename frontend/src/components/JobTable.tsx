import { useEffect, useMemo, useState, type ReactNode } from "react";
import type { JobRow } from "../api/client";

interface Props {
  rows: JobRow[];
  selected: Set<string>;
  onSelect: (ids: Set<string>) => void;
  onPositionClick: (job: JobRow) => void;
  /** When given, the X buttons are rendered; the promise settles when the request is done. */
  onExcludeCompany?: (row: JobRow) => Promise<void>;
  onExcludePosition?: (row: JobRow) => Promise<void>;
}

type SortDir = "asc" | "desc";
type SortValue = number | string | null;

interface Actions {
  onPositionClick: (job: JobRow) => void;
  excludeCompany?: (row: JobRow) => void;
  excludePosition?: (row: JobRow) => void;
  isPending: (id: string) => boolean;
}

interface Column {
  key: string;
  label: string;
  render: (row: JobRow, actions: Actions) => ReactNode;
  /** Omitted = not sortable. */
  sortValue?: (row: JobRow) => SortValue;
  /** Header tooltip prefix; replaces the default text. */
  hint?: string;
  /** text = case-insensitive "contains" on `filterText`; number = min/max on `sortValue`. */
  filter?: "text" | "number";
  filterText?: (row: JobRow) => string;
  cellClass?: (row: JobRow) => string | undefined;
}

/** Company key as the backend computes it. */
const companyKey = (c: string) => c.trim().toLowerCase();

/** 88.4 -> "+88%", 0 -> "0%", -12 -> "-12%", null -> null. */
export function formatGrowth(pct: number | null | undefined): string | null {
  if (pct == null) return null;
  const n = Math.round(pct);
  return n > 0 ? `+${n}%` : `${n}%`;
}

const UNIT_MINUTES: Record<string, number> = {
  minute: 1,
  hour: 60,
  day: 1440,
  week: 10080,
  month: 43200,
  year: 525600,
};

/** "5 hours ago" -> 300; "Reposted 2 weeks ago" -> 20160; unknown -> null. */
export function publishedAgeMinutes(text: string): number | null {
  const m = /(\d+)\s*(minute|hour|day|week|month|year)/i.exec(text);
  if (!m) return /just now|moments? ago/i.test(text) ? 0 : null;
  return Number(m[1]) * UNIT_MINUTES[m[2].toLowerCase()];
}

/** "Over 100 applicants" -> 100; "" -> null. */
function firstNumber(text: string | null | undefined): number | null {
  const m = /\d[\d,]*/.exec(text ?? "");
  return m ? Number(m[0].replace(/,/g, "")) : null;
}

const text = (v: string | null | undefined): SortValue => (v ? v.toLowerCase() : null);

const COLUMNS: Column[] = [
  {
    key: "company",
    label: "Company",
    render: (r, a) => (
      <>
        {r.company}
        {a.excludeCompany && (
          <button
            className="x-btn"
            data-testid="exclude-company"
            aria-label={`Exclude company ${r.company}`}
            title="Hide this company now and in future searches"
            disabled={a.isPending(`c:${companyKey(r.company)}`)}
            onClick={() => a.excludeCompany?.(r)}
          >
            X
          </button>
        )}
      </>
    ),
    sortValue: (r) => text(r.company),
    filter: "text",
    filterText: (r) => r.company,
  },
  {
    key: "position",
    label: "Position",
    render: (r, a) => (
      <>
        <button className="link-btn" onClick={() => a.onPositionClick(r)}>
          {r.position}
        </button>
        {r.already_applied && <span className="badge">Applied on LI</span>}
        {r.top_applicant && (
          <>
            {" "}
            <span
              className="badge"
              data-testid="top-applicant-tag"
              title="LinkedIn says you'd be a top applicant"
            >
              Top applicant
            </span>
          </>
        )}
        {a.excludePosition && (
          <button
            className="x-btn"
            data-testid="exclude-position"
            aria-label={`Exclude position ${r.position}`}
            title="Hide this job now and in future searches"
            disabled={a.isPending(`p:${r.job_id}`)}
            onClick={() => a.excludePosition?.(r)}
          >
            X
          </button>
        )}
      </>
    ),
    sortValue: (r) => text(r.position),
    filter: "text",
    filterText: (r) => r.position,
  },
  {
    key: "published",
    label: "Published",
    render: (r) => r.published,
    sortValue: (r) => publishedAgeMinutes(r.published),
    filter: "text",
    filterText: (r) => r.published,
  },
  {
    key: "applicant_count",
    label: "Applicants",
    render: (r) => r.applicant_count || "",
    sortValue: (r) => firstNumber(r.applicant_count),
    filter: "number",
  },
  {
    key: "employees_on_linkedin",
    label: "Employees",
    render: (r) =>
      r.employees_on_linkedin != null ? (
        <span title="Members who list this company as their employer on LinkedIn">
          {r.employees_on_linkedin.toLocaleString()}
        </span>
      ) : (
        "—"
      ),
    sortValue: (r) => r.employees_on_linkedin ?? null,
    filter: "number",
  },
  {
    key: "headcount_growth_pct",
    label: "Growth",
    hint: "Company-wide headcount growth over 2 years (LinkedIn Premium). Click to sort, drag to move",
    render: (r) => {
      const text = formatGrowth(r.headcount_growth_pct);
      if (text == null) return null;
      return (
        <>
          {text}
          {r.fast_growing && (
            <>
              {" "}
              <span className="badge" data-testid="fast-growing-tag">
                Fast growing
              </span>
            </>
          )}
        </>
      );
    },
    sortValue: (r) => r.headcount_growth_pct ?? null,
    filter: "number",
    cellClass: (r) => ((r.headcount_growth_pct ?? 0) > 20 ? "hl-good" : undefined),
  },
  {
    key: "match_score",
    label: "Score",
    render: (r) => r.match_score?.toFixed(1) ?? "—",
    sortValue: (r) => r.match_score ?? null,
    filter: "number",
    cellClass: (r) =>
      r.match_score == null ? undefined : r.match_score > 70 ? "hl-good" : r.match_score < 50 ? "hl-bad" : undefined,
  },
  {
    key: "location",
    label: "Location",
    render: (r) => r.location,
    sortValue: (r) => text(r.location),
    filter: "text",
    filterText: (r) => r.location,
  },
  {
    key: "work_type",
    label: "Work type",
    render: (r) => r.work_type,
    sortValue: (r) => text(r.work_type),
    filter: "text",
    filterText: (r) => r.work_type,
  },
  {
    key: "lifecycle_status",
    label: "Status",
    render: (r) => r.lifecycle_status && <span className="badge">{r.lifecycle_status}</span>,
    sortValue: (r) => text(r.lifecycle_status),
    filter: "text",
    filterText: (r) => r.lifecycle_status ?? "",
  },
  {
    key: "url",
    label: "URL",
    render: (r) => (
      <a href={r.url} target="_blank" rel="noreferrer">
        Open
      </a>
    ),
    filter: "text",
    filterText: (r) => r.url,
  },
];

const DEFAULT_ORDER = COLUMNS.map((c) => c.key);
const BY_KEY = new Map(COLUMNS.map((c) => [c.key, c]));
const ORDER_STORAGE_KEY = "rr.jobTable.columnOrder";

/** Saved order, minus columns that no longer exist, plus new columns at their default spot. */
function loadOrder(): string[] {
  try {
    const saved = JSON.parse(localStorage.getItem(ORDER_STORAGE_KEY) || "null");
    if (!Array.isArray(saved)) return DEFAULT_ORDER;
    const order = saved.filter((k): k is string => typeof k === "string" && BY_KEY.has(k));
    DEFAULT_ORDER.forEach((k, i) => {
      if (!order.includes(k)) order.splice(Math.min(i, order.length), 0, k);
    });
    return order;
  } catch {
    return DEFAULT_ORDER;
  }
}

function compareValues(va: SortValue, vb: SortValue, dir: SortDir): number {
  // Empty values always go last, whatever the direction.
  if (va === null && vb === null) return 0;
  if (va === null) return 1;
  if (vb === null) return -1;
  const cmp =
    typeof va === "number" && typeof vb === "number" ? va - vb : String(va).localeCompare(String(vb));
  return dir === "asc" ? cmp : -cmp;
}

interface Bounds {
  min: string;
  max: string;
}

/** Empty or non-numeric bound = no bound. */
function bound(v: string): number | null {
  const n = v.trim() === "" ? NaN : Number(v);
  return Number.isNaN(n) ? null : n;
}

export function JobTable({
  rows,
  selected,
  onSelect,
  onPositionClick,
  onExcludeCompany,
  onExcludePosition,
}: Props) {
  const [sort, setSort] = useState<{ key: string; dir: SortDir } | null>(null);
  const [order, setOrder] = useState<string[]>(loadOrder);
  const [dragKey, setDragKey] = useState<string | null>(null);
  const [dropKey, setDropKey] = useState<string | null>(null);
  const [textFilters, setTextFilters] = useState<Record<string, string>>({});
  const [numFilters, setNumFilters] = useState<Record<string, Bounds>>({});
  const [pending, setPending] = useState<Set<string>>(new Set());

  useEffect(() => {
    try {
      localStorage.setItem(ORDER_STORAGE_KEY, JSON.stringify(order));
    } catch {
      /* storage unavailable: the order just isn't remembered */
    }
  }, [order]);

  const columns = order.map((k) => BY_KEY.get(k)!);
  const isDefaultOrder = order.join() === DEFAULT_ORDER.join();

  const filteredRows = useMemo(() => {
    const tests: ((r: JobRow) => boolean)[] = [];
    for (const c of COLUMNS) {
      const needle = (textFilters[c.key] ?? "").toLowerCase();
      if (c.filter === "text" && needle && c.filterText) {
        const get = c.filterText;
        tests.push((r) => get(r).toLowerCase().includes(needle));
      }
      const b = numFilters[c.key];
      const lo = b ? bound(b.min) : null;
      const hi = b ? bound(b.max) : null;
      if (c.filter === "number" && c.sortValue && (lo !== null || hi !== null)) {
        const get = c.sortValue;
        tests.push((r) => {
          const v = get(r);
          if (typeof v !== "number") return false; // null fails a set bound
          return (lo === null || v >= lo) && (hi === null || v <= hi);
        });
      }
    }
    return tests.length ? rows.filter((r) => tests.every((t) => t(r))) : rows;
  }, [rows, textFilters, numFilters]);

  const sortedRows = useMemo(() => {
    const col = sort && BY_KEY.get(sort.key);
    if (!sort || !col?.sortValue) return filteredRows; // server order: newest first, then score
    const value = col.sortValue;
    return [...filteredRows].sort((a, b) => compareValues(value(a), value(b), sort.dir));
  }, [filteredRows, sort]);

  const runExclude = (id: string, action: () => Promise<void>) => {
    setPending((p) => new Set(p).add(id));
    void action().finally(() =>
      setPending((p) => {
        const next = new Set(p);
        next.delete(id);
        return next;
      })
    );
  };
  const actions: Actions = {
    onPositionClick,
    excludeCompany:
      onExcludeCompany && ((r) => runExclude(`c:${companyKey(r.company)}`, () => onExcludeCompany(r))),
    excludePosition:
      onExcludePosition && ((r) => runExclude(`p:${r.job_id}`, () => onExcludePosition(r))),
    isPending: (id) => pending.has(id),
  };

  // Click cycles: ascending -> descending -> original order.
  const onHeaderClick = (key: string) => {
    setSort((s) => {
      if (!s || s.key !== key) return { key, dir: "asc" };
      if (s.dir === "asc") return { key, dir: "desc" };
      return null;
    });
  };

  const moveColumn = (from: string, to: string) => {
    if (from === to) return;
    setOrder((prev) => {
      const next = prev.filter((k) => k !== from);
      next.splice(next.indexOf(to) + (prev.indexOf(from) < prev.indexOf(to) ? 1 : 0), 0, from);
      return next;
    });
  };

  const toggle = (id: string) => {
    const next = new Set(selected);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    onSelect(next);
  };

  // Select-all acts on the visible (filtered) rows only.
  const allVisibleSelected = sortedRows.length > 0 && sortedRows.every((r) => selected.has(r.job_id));
  const toggleAll = () => {
    const next = new Set(selected);
    sortedRows.forEach((r) => (allVisibleSelected ? next.delete(r.job_id) : next.add(r.job_id)));
    onSelect(next);
  };

  return (
    <>
      <div className="table-hint">
        Click a header to sort, drag it to reorder columns.
        {!isDefaultOrder && (
          <button className="link-btn" data-testid="reset-columns" onClick={() => setOrder(DEFAULT_ORDER)}>
            Reset column order
          </button>
        )}
      </div>
      <table className="job-table">
        <thead>
          <tr>
            <th>
              <input type="checkbox" checked={allVisibleSelected} onChange={toggleAll} />
            </th>
            {columns.map((c) => {
              const active = sort?.key === c.key;
              const classes = [
                c.sortValue ? "sortable" : "",
                "draggable",
                dragKey === c.key ? "dragging" : "",
                dropKey === c.key && dragKey !== c.key ? "drop-target" : "",
              ];
              return (
                <th
                  key={c.key}
                  className={classes.filter(Boolean).join(" ")}
                  data-testid={`col-${c.key}`}
                  aria-sort={active ? (sort.dir === "asc" ? "ascending" : "descending") : undefined}
                  draggable
                  onDragStart={(e) => {
                    setDragKey(c.key);
                    e.dataTransfer.effectAllowed = "move";
                    e.dataTransfer.setData("text/plain", c.key);
                  }}
                  onDragOver={(e) => {
                    e.preventDefault();
                    setDropKey(c.key);
                  }}
                  onDragLeave={() => setDropKey((k) => (k === c.key ? null : k))}
                  onDrop={(e) => {
                    e.preventDefault();
                    const from = e.dataTransfer.getData("text/plain") || dragKey;
                    if (from) moveColumn(from, c.key);
                    setDragKey(null);
                    setDropKey(null);
                  }}
                  onDragEnd={() => {
                    setDragKey(null);
                    setDropKey(null);
                  }}
                  onClick={c.sortValue ? () => onHeaderClick(c.key) : undefined}
                  title={c.hint ?? (c.sortValue ? "Click to sort, drag to move" : "Drag to move")}
                >
                  {c.label}
                  {c.sortValue && (
                    <span className="sort-arrow">
                      {active ? (sort.dir === "asc" ? " ▲" : " ▼") : " ↕"}
                    </span>
                  )}
                </th>
              );
            })}
          </tr>
          <tr data-testid="filter-row">
            <th />
            {columns.map((c) => (
              <th key={c.key} className="filter-cell">
                {c.filter === "text" && (
                  <input
                    type="search"
                    aria-label={`Filter ${c.label}`}
                    data-testid={`filter-${c.key}`}
                    placeholder="contains"
                    value={textFilters[c.key] ?? ""}
                    onChange={(e) => setTextFilters((f) => ({ ...f, [c.key]: e.target.value }))}
                  />
                )}
                {c.filter === "number" &&
                  (["min", "max"] as const).map((side) => (
                    <input
                      key={side}
                      type="number"
                      aria-label={`${side === "min" ? "Min" : "Max"} ${c.label}`}
                      data-testid={`filter-${c.key}-${side}`}
                      placeholder={side}
                      value={numFilters[c.key]?.[side] ?? ""}
                      onChange={(e) =>
                        setNumFilters((f) => ({
                          ...f,
                          [c.key]: { ...(f[c.key] ?? { min: "", max: "" }), [side]: e.target.value },
                        }))
                      }
                    />
                  ))}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {sortedRows.map((row) => (
            <tr key={row.job_id} className={row.dimmed ? "dimmed" : ""}>
              <td>
                <input
                  type="checkbox"
                  checked={selected.has(row.job_id)}
                  onChange={() => toggle(row.job_id)}
                />
              </td>
              {columns.map((c) => (
                <td key={c.key} className={c.cellClass?.(row)}>
                  {c.render(row, actions)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
