import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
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
  /**
   * list = pick values from a checkbox list of the column's distinct `filterText` values;
   * condition = ">=" or "<=" a number, compared with `sortValue`.
   */
  filter: "list" | "condition";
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
    filter: "list",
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
    filter: "list",
    filterText: (r) => r.position,
  },
  {
    key: "published",
    label: "Published",
    render: (r) => r.published,
    sortValue: (r) => publishedAgeMinutes(r.published),
    filter: "list",
    filterText: (r) => r.published,
  },
  {
    key: "applicant_count",
    label: "Applicants",
    render: (r) => r.applicant_count || "",
    sortValue: (r) => firstNumber(r.applicant_count),
    filter: "list",
    filterText: (r) => r.applicant_count ?? "",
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
    filter: "condition",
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
    filter: "condition",
    cellClass: (r) => ((r.headcount_growth_pct ?? 0) > 20 ? "hl-good" : undefined),
  },
  {
    key: "match_score",
    label: "Score",
    render: (r) => r.match_score?.toFixed(1) ?? "—",
    sortValue: (r) => r.match_score ?? null,
    filter: "condition",
    cellClass: (r) =>
      r.match_score == null ? undefined : r.match_score > 70 ? "hl-good" : r.match_score < 50 ? "hl-bad" : undefined,
  },
  {
    key: "location",
    label: "Location",
    render: (r) => r.location,
    sortValue: (r) => text(r.location),
    filter: "list",
    filterText: (r) => r.location,
  },
  {
    key: "work_type",
    label: "Work type",
    render: (r) => r.work_type,
    sortValue: (r) => text(r.work_type),
    filter: "list",
    filterText: (r) => r.work_type,
  },
  {
    key: "lifecycle_status",
    label: "Status",
    render: (r) => r.lifecycle_status && <span className="badge">{r.lifecycle_status}</span>,
    sortValue: (r) => text(r.lifecycle_status),
    filter: "list",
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
    filter: "list",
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

export interface SortKey {
  key: string;
  dir: SortDir;
}

/**
 * Sort after a header click. A plain click sorts by that column alone and cycles
 * ascending -> descending -> original order. Shift+click keeps the other sorted columns:
 * it adds the column last (ascending), flips it to descending, then removes it.
 */
export function nextSort(sort: SortKey[], key: string, add: boolean): SortKey[] {
  const i = sort.findIndex((k) => k.key === key);
  if (!add) {
    if (sort.length === 1 && i === 0) return sort[0].dir === "asc" ? [{ key, dir: "desc" }] : [];
    return [{ key, dir: "asc" }];
  }
  if (i < 0) return [...sort, { key, dir: "asc" }];
  if (sort[i].dir === "asc") return sort.map((k, j) => (j === i ? { key, dir: "desc" } : k));
  return sort.filter((_, j) => j !== i);
}

type CondOp = "none" | "gte" | "lte";

interface Condition {
  op: CondOp;
  value: string;
}

const NO_CONDITION: Condition = { op: "none", value: "" };
const BLANK_LABEL = "(Blanks)";

type RowTest = (r: JobRow) => boolean;

/** The filter of one column, or null when it lets every row through. */
function columnTest(c: Column, excluded: Set<string> | undefined, cond: Condition | undefined): RowTest | null {
  if (c.filter === "list") {
    if (!excluded?.size || !c.filterText) return null;
    const get = c.filterText;
    return (r) => !excluded.has(get(r));
  }
  if (!cond || cond.op === "none" || cond.value.trim() === "" || !c.sortValue) return null;
  const n = Number(cond.value);
  if (Number.isNaN(n)) return null; // an unfinished number filters nothing
  const get = c.sortValue;
  const op = cond.op;
  return (r) => {
    const v = get(r);
    if (typeof v !== "number") return false; // an empty value fails a set condition
    return op === "gte" ? v >= n : v <= n;
  };
}

function FunnelIcon() {
  return (
    <svg width="11" height="11" viewBox="0 0 16 16" aria-hidden="true">
      <path d="M1 2h14l-5.5 6.5V14l-3-1.5V8.5z" fill="currentColor" />
    </svg>
  );
}

interface MenuProps {
  column: Column;
  /** The column's header cell; the menu opens under it and follows it when the table scrolls. */
  anchor: HTMLElement;
  /** Distinct values of a list column, already ordered. */
  values: string[];
  excluded: Set<string>;
  condition: Condition;
  sort: SortKey[];
  onExcluded: (next: Set<string>) => void;
  onCondition: (next: Condition) => void;
  onSort: (next: SortKey[]) => void;
  onClose: () => void;
}

const MENU_WIDTH = 290;

/** Sort and filter menu of one column, like a spreadsheet's filter dropdown. Changes apply at once. */
function FilterMenu({
  column,
  anchor,
  values,
  excluded,
  condition,
  sort,
  onExcluded,
  onCondition,
  onSort,
  onClose,
}: MenuProps) {
  const ref = useRef<HTMLDivElement>(null);
  const [query, setQuery] = useState("");
  const [rect, setRect] = useState(() => anchor.getBoundingClientRect());

  useEffect(() => {
    const inside = (t: EventTarget | null) => !!ref.current && t instanceof Node && ref.current.contains(t);
    const onDown = (e: MouseEvent) => !inside(e.target) && onClose();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    // The menu is fixed to the window: when the page or table scrolls, move it with its header.
    const follow = (e: Event) => !inside(e.target) && setRect(anchor.getBoundingClientRect());
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    window.addEventListener("scroll", follow, true);
    window.addEventListener("resize", follow);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
      window.removeEventListener("scroll", follow, true);
      window.removeEventListener("resize", follow);
    };
  }, [anchor, onClose]);

  const isNumber = column.filter === "condition";
  const ascLabel = isNumber ? "smallest → largest" : "A → Z";
  const descLabel = isNumber ? "largest → smallest" : "Z → A";
  const others = sort.filter((k) => k.key !== column.key);
  const inSort = others.length !== sort.length;
  const sortBy = (dir: SortDir, then: boolean) => {
    onSort([...(then ? others : []), { key: column.key, dir }]);
    onClose();
  };

  const needle = query.trim().toLowerCase();
  const shown = needle ? values.filter((v) => (v || BLANK_LABEL).toLowerCase().includes(needle)) : values;
  const setShown = (checked: boolean) => {
    const next = new Set(excluded);
    shown.forEach((v) => (checked ? next.delete(v) : next.add(v)));
    onExcluded(next);
  };
  const toggleValue = (v: string) => {
    const next = new Set(excluded);
    if (next.has(v)) next.delete(v);
    else next.add(v);
    onExcluded(next);
  };
  const active = isNumber ? columnTest(column, undefined, condition) !== null : excluded.size > 0;

  const left = Math.max(8, Math.min(rect.left, window.innerWidth - MENU_WIDTH - 8));
  const top = rect.bottom + 2;

  return (
    <div
      ref={ref}
      className="filter-menu"
      role="dialog"
      aria-label={`Sort and filter ${column.label}`}
      data-testid="filter-menu"
      style={{ left, top, width: MENU_WIDTH, maxHeight: window.innerHeight - top - 8 }}
    >
      {column.sortValue && (
        <div className="menu-section">
          <button className="menu-item" data-testid="sort-asc" onClick={() => sortBy("asc", false)}>
            Sort {ascLabel}
          </button>
          <button className="menu-item" data-testid="sort-desc" onClick={() => sortBy("desc", false)}>
            Sort {descLabel}
          </button>
          {others.length > 0 && (
            <>
              <button className="menu-item" data-testid="then-sort-asc" onClick={() => sortBy("asc", true)}>
                Then sort {ascLabel}
              </button>
              <button className="menu-item" data-testid="then-sort-desc" onClick={() => sortBy("desc", true)}>
                Then sort {descLabel}
              </button>
            </>
          )}
          {inSort && (
            <button
              className="menu-item"
              data-testid="sort-remove"
              onClick={() => {
                onSort(others);
                onClose();
              }}
            >
              Remove from sort
            </button>
          )}
        </div>
      )}
      {isNumber ? (
        <div className="menu-section">
          <div className="menu-title">Filter by condition</div>
          <select
            aria-label="Condition"
            data-testid="filter-op"
            value={condition.op}
            onChange={(e) => onCondition({ ...condition, op: e.target.value as CondOp })}
          >
            <option value="none">None</option>
            <option value="gte">Greater than or equal to</option>
            <option value="lte">Less than or equal to</option>
          </select>
          {condition.op !== "none" && (
            <input
              type="number"
              aria-label="Value"
              data-testid="filter-value"
              placeholder="Value"
              autoFocus
              value={condition.value}
              onChange={(e) => onCondition({ ...condition, value: e.target.value })}
            />
          )}
        </div>
      ) : (
        <div className="menu-section">
          <div className="menu-title">Filter by values</div>
          <div className="menu-links">
            <span>
              <button className="link-btn" data-testid="filter-select-all" onClick={() => setShown(true)}>
                Select all {shown.length}
              </button>
              {" - "}
              <button className="link-btn" data-testid="filter-clear-all" onClick={() => setShown(false)}>
                Clear
              </button>
            </span>
            <span className="menu-count">Displaying {shown.length}</span>
          </div>
          <input
            type="search"
            aria-label="Search values"
            data-testid="filter-search"
            placeholder="Search"
            autoFocus
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <ul className="value-list" data-testid="filter-values">
            {shown.map((v) => (
              <li key={v}>
                <label>
                  <input type="checkbox" checked={!excluded.has(v)} onChange={() => toggleValue(v)} />
                  <span className={v ? undefined : "muted"}>{v || BLANK_LABEL}</span>
                </label>
              </li>
            ))}
            {shown.length === 0 && <li className="muted">No matching values</li>}
          </ul>
        </div>
      )}
      <div className="menu-footer">
        <button
          data-testid="filter-reset"
          disabled={!active}
          onClick={() => (isNumber ? onCondition(NO_CONDITION) : onExcluded(new Set()))}
        >
          Clear filter
        </button>
        <button className="primary" data-testid="filter-done" onClick={onClose}>
          Done
        </button>
      </div>
    </div>
  );
}

export function JobTable({
  rows,
  selected,
  onSelect,
  onPositionClick,
  onExcludeCompany,
  onExcludePosition,
}: Props) {
  const [sort, setSort] = useState<SortKey[]>([]);
  const [order, setOrder] = useState<string[]>(loadOrder);
  const [dragKey, setDragKey] = useState<string | null>(null);
  const [dropKey, setDropKey] = useState<string | null>(null);
  /** Per list column: the values whose checkbox is cleared. New values show up checked. */
  const [excludedValues, setExcludedValues] = useState<Record<string, Set<string>>>({});
  const [conditions, setConditions] = useState<Record<string, Condition>>({});
  const [menu, setMenu] = useState<{ key: string; anchor: HTMLElement } | null>(null);
  const [pending, setPending] = useState<Set<string>>(new Set());
  const closeMenu = useCallback(() => setMenu(null), []);

  useEffect(() => {
    try {
      localStorage.setItem(ORDER_STORAGE_KEY, JSON.stringify(order));
    } catch {
      /* storage unavailable: the order just isn't remembered */
    }
  }, [order]);

  const columns = order.map((k) => BY_KEY.get(k)!);
  const isDefaultOrder = order.join() === DEFAULT_ORDER.join();

  /** Active filters by column key. */
  const tests = useMemo(() => {
    const out: Record<string, RowTest> = {};
    for (const c of COLUMNS) {
      const t = columnTest(c, excludedValues[c.key], conditions[c.key]);
      if (t) out[c.key] = t;
    }
    return out;
  }, [excludedValues, conditions]);

  const filteredRows = useMemo(() => {
    const all = Object.values(tests);
    return all.length ? rows.filter((r) => all.every((t) => t(r))) : rows;
  }, [rows, tests]);

  const sortedRows = useMemo(() => {
    const keys = sort.flatMap((s) => {
      const get = BY_KEY.get(s.key)?.sortValue;
      return get ? [{ get, dir: s.dir }] : [];
    });
    if (!keys.length) return filteredRows; // server order: newest first, then score
    // Array.sort is stable, so rows equal on every key keep the server order.
    return [...filteredRows].sort((a, b) => {
      for (const k of keys) {
        const cmp = compareValues(k.get(a), k.get(b), k.dir);
        if (cmp) return cmp;
      }
      return 0;
    });
  }, [filteredRows, sort]);

  // The open menu lists the values left by the other columns' filters, plus its own cleared ones.
  const menuValues = useMemo(() => {
    const c = menu && BY_KEY.get(menu.key);
    if (!c || c.filter !== "list" || !c.filterText) return [];
    const others = Object.entries(tests)
      .filter(([k]) => k !== c.key)
      .map(([, t]) => t);
    const sample = new Map<string, JobRow | null>();
    for (const r of rows) {
      const v = c.filterText(r);
      if (!sample.has(v) && others.every((t) => t(r))) sample.set(v, r);
    }
    for (const v of excludedValues[c.key] ?? []) if (!sample.has(v)) sample.set(v, null);
    const sortValue = c.sortValue;
    return [...sample.entries()]
      .sort(([va, ra], [vb, rb]) => {
        if (!va !== !vb) return va ? -1 : 1; // blanks last
        const byValue =
          sortValue && ra && rb ? compareValues(sortValue(ra), sortValue(rb), "asc") : 0;
        return byValue || va.localeCompare(vb);
      })
      .map(([v]) => v);
  }, [menu, rows, tests, excludedValues]);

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

  const filtering = Object.keys(tests).length > 0;
  const menuColumn = menu && BY_KEY.get(menu.key);

  return (
    <>
      <div className="table-hint">
        <span>Click a header to sort, Shift+click to add another sort, use the funnel to filter, drag to reorder.</span>
        {filtering && (
          <span data-testid="filtered-count">
            Showing {sortedRows.length} of {rows.length}
          </span>
        )}
        {filtering && (
          <button
            className="link-btn"
            data-testid="clear-filters"
            onClick={() => {
              setExcludedValues({});
              setConditions({});
            }}
          >
            Clear filters
          </button>
        )}
        {sort.length > 0 && (
          <button className="link-btn" data-testid="clear-sort" onClick={() => setSort([])}>
            Clear sort
          </button>
        )}
        {!isDefaultOrder && (
          <button className="link-btn" data-testid="reset-columns" onClick={() => setOrder(DEFAULT_ORDER)}>
            Reset column order
          </button>
        )}
      </div>
      <div className="table-scroll">
        <table className="job-table">
          <thead>
            <tr>
              <th>
                <input type="checkbox" checked={allVisibleSelected} onChange={toggleAll} />
              </th>
              {columns.map((c) => {
                const rank = sort.findIndex((k) => k.key === c.key);
                const sorted = rank >= 0 ? sort[rank] : null;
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
                    aria-sort={sorted ? (sorted.dir === "asc" ? "ascending" : "descending") : undefined}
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
                    onClick={c.sortValue ? (e) => setSort((s) => nextSort(s, c.key, e.shiftKey)) : undefined}
                    title={
                      c.hint ??
                      (c.sortValue ? "Click to sort, Shift+click to add to the sort, drag to move" : "Drag to move")
                    }
                  >
                    {c.label}
                    {c.sortValue && (
                      <span className="sort-arrow">
                        {sorted ? (sorted.dir === "asc" ? " ▲" : " ▼") : " ↕"}
                        {sorted && sort.length > 1 && (
                          <sup className="sort-rank" data-testid="sort-rank">
                            {rank + 1}
                          </sup>
                        )}
                      </span>
                    )}
                    <button
                      type="button"
                      className={tests[c.key] ? "filter-btn active" : "filter-btn"}
                      aria-label={`Filter ${c.label}`}
                      aria-expanded={menu?.key === c.key}
                      data-testid={`filter-btn-${c.key}`}
                      title={tests[c.key] ? "Filtered: click to change" : "Sort and filter"}
                      draggable={false}
                      // Stops the menu's outside-click handler, so a second click closes the menu.
                      onMouseDown={(e) => e.stopPropagation()}
                      onClick={(e) => {
                        e.stopPropagation(); // not a header click: no sorting
                        const anchor = e.currentTarget.closest("th")!;
                        setMenu((m) => (m?.key === c.key ? null : { key: c.key, anchor }));
                      }}
                    >
                      <FunnelIcon />
                    </button>
                  </th>
                );
              })}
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
      </div>
      {menu && menuColumn && (
        <FilterMenu
          key={menu.key}
          column={menuColumn}
          anchor={menu.anchor}
          values={menuValues}
          excluded={excludedValues[menu.key] ?? new Set()}
          condition={conditions[menu.key] ?? NO_CONDITION}
          sort={sort}
          onExcluded={(next) => setExcludedValues((f) => ({ ...f, [menu.key]: next }))}
          onCondition={(next) => setConditions((f) => ({ ...f, [menu.key]: next }))}
          onSort={setSort}
          onClose={closeMenu}
        />
      )}
    </>
  );
}
