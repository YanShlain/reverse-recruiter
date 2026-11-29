import { useMemo, useState } from "react";
import type { JobRow } from "../api/client";

interface Props {
  rows: JobRow[];
  selected: Set<string>;
  onSelect: (ids: Set<string>) => void;
  onPositionClick: (job: JobRow) => void;
}

type SortKey =
  | "company"
  | "position"
  | "published"
  | "applicant_count"
  | "match_score"
  | "location"
  | "work_type"
  | "salary"
  | "lifecycle_status";
type SortDir = "asc" | "desc";

const COLUMNS: { key: SortKey; label: string }[] = [
  { key: "company", label: "Company" },
  { key: "position", label: "Position" },
  { key: "published", label: "Published" },
  { key: "applicant_count", label: "Applicants" },
  { key: "match_score", label: "Score" },
  { key: "location", label: "Location" },
  { key: "work_type", label: "Work type" },
  { key: "salary", label: "Salary" },
  { key: "lifecycle_status", label: "Status" },
];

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

function sortValue(row: JobRow, key: SortKey): number | string | null {
  switch (key) {
    case "published":
      return publishedAgeMinutes(row.published);
    case "applicant_count":
      return firstNumber(row.applicant_count);
    case "match_score":
      return row.match_score ?? null;
    default: {
      const v = row[key];
      return v ? String(v).toLowerCase() : null;
    }
  }
}

function compareRows(a: JobRow, b: JobRow, key: SortKey, dir: SortDir): number {
  const va = sortValue(a, key);
  const vb = sortValue(b, key);
  // Empty values always go last, whatever the direction.
  if (va === null && vb === null) return 0;
  if (va === null) return 1;
  if (vb === null) return -1;
  const cmp = typeof va === "number" && typeof vb === "number"
    ? va - vb
    : String(va).localeCompare(String(vb));
  return dir === "asc" ? cmp : -cmp;
}

export function JobTable({ rows, selected, onSelect, onPositionClick }: Props) {
  const [sort, setSort] = useState<{ key: SortKey; dir: SortDir } | null>(null);

  const sortedRows = useMemo(() => {
    if (!sort) return rows; // server order: newest first, then score
    return [...rows].sort((a, b) => compareRows(a, b, sort.key, sort.dir));
  }, [rows, sort]);

  // Click cycles: ascending -> descending -> original order.
  const onHeaderClick = (key: SortKey) => {
    setSort((s) => {
      if (!s || s.key !== key) return { key, dir: "asc" };
      if (s.dir === "asc") return { key, dir: "desc" };
      return null;
    });
  };

  const toggle = (id: string) => {
    const next = new Set(selected);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    onSelect(next);
  };

  const toggleAll = () => {
    if (selected.size === rows.length) onSelect(new Set());
    else onSelect(new Set(rows.map((r) => r.job_id)));
  };

  return (
    <table className="job-table">
      <thead>
        <tr>
          <th>
            <input
              type="checkbox"
              checked={rows.length > 0 && selected.size === rows.length}
              onChange={toggleAll}
            />
          </th>
          {COLUMNS.map((c) => {
            const active = sort?.key === c.key;
            return (
              <th
                key={c.key}
                className="sortable"
                data-testid={`sort-${c.key}`}
                aria-sort={active ? (sort.dir === "asc" ? "ascending" : "descending") : "none"}
                onClick={() => onHeaderClick(c.key)}
                title="Click to sort"
              >
                {c.label}
                <span className="sort-arrow">{active ? (sort.dir === "asc" ? " ▲" : " ▼") : " ↕"}</span>
              </th>
            );
          })}
          <th>URL</th>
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
            <td>{row.company}</td>
            <td>
              <button className="link-btn" onClick={() => onPositionClick(row)}>
                {row.position}
              </button>
              {row.already_applied && <span className="badge">Applied on LI</span>}
            </td>
            <td>{row.published}</td>
            <td>{row.applicant_count || ""}</td>
            <td>{row.match_score?.toFixed(1) ?? "—"}</td>
            <td>{row.location}</td>
            <td>{row.work_type}</td>
            <td>{row.salary || "—"}</td>
            <td>
              {row.lifecycle_status && (
                <span className="badge">{row.lifecycle_status}</span>
              )}
            </td>
            <td>
              <a href={row.url} target="_blank" rel="noreferrer">
                Open
              </a>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
