import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, type JobRow, type PipelineJob } from "../api/client";
import { DetailsPanel } from "../components/DetailsPanel";
import { JobTable } from "../components/JobTable";
import { openJobUrls } from "../utils/applyBatch";

const FILTERS = [
  { key: "in_progress", label: "In progress" },
  { key: "applied", label: "Applied" },
  { key: "skipped", label: "Skipped" },
] as const;

export function PipelinePage() {
  const [params] = useSearchParams();
  const rawFilter = params.get("filter") || "in_progress";
  // "submitted" was merged into "applied"; old links still land on the Applied tab.
  const filter = rawFilter === "submitted" ? "applied" : rawFilter;
  const includeRejected = params.get("rejected") === "true";
  const qc = useQueryClient();
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [selectedJob, setSelectedJob] = useState<PipelineJob | null>(null);

  const query = useQuery({
    queryKey: ["pipeline", filter, includeRejected],
    queryFn: () =>
      api.listPipeline(filter, filter === "applied" && includeRejected),
  });

  const rows: JobRow[] = useMemo(
    () =>
      (query.data || []).map((j) => ({
        ...j,
        salary: j.salary || "—",
        dimmed: false,
      })),
    [query.data]
  );

  const confirmMutation = useMutation({
    mutationFn: (action: "applied" | "skipped") =>
      api.confirm([...selected], action),
    onSuccess: () => {
      setSelected(new Set());
      qc.invalidateQueries({ queryKey: ["pipeline"] });
    },
  });

  const applyMutation = useMutation({
    mutationFn: async () => {
      const res = await api.apply([...selected]);
      const urls = res.jobs.map((j) => j.url);
      await openJobUrls(urls, async (remaining) =>
        window.confirm(`${remaining} tabs remaining. Open next batch of 5?`)
      );
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["pipeline"] }),
  });

  const markRejected = async (jobId: string) => {
    await api.updateJob(jobId, { rejected: true });
    qc.invalidateQueries({ queryKey: ["pipeline"] });
  };

  const handlePositionClick = async (job: JobRow) => {
    const full = await api.getJob(job.job_id);
    setSelectedJob(full);
  };

  return (
    <div className={selectedJob ? "page split with-details" : "page split"}>
      <div className="main-pane fill">
        <h1>Pipeline</h1>
        <nav className="subnav">
          {FILTERS.map((f) => (
            <Link
              key={f.key}
              to={`/pipeline?filter=${f.key}`}
              className={filter === f.key ? "active" : ""}
            >
              {f.label}
            </Link>
          ))}
          {filter === "applied" && (
            <Link
              to="/pipeline?filter=applied&rejected=true"
              className={includeRejected ? "active" : ""}
            >
              Include rejected
            </Link>
          )}
        </nav>
        {filter === "in_progress" && (
          <div className="toolbar review">
            <span>Review queue — confirm after applying on LinkedIn</span>
            <button
              disabled={selected.size === 0}
              onClick={() => confirmMutation.mutate("applied")}
            >
              Confirm applied
            </button>
            <button
              disabled={selected.size === 0}
              onClick={() => confirmMutation.mutate("skipped")}
            >
              Confirm skipped
            </button>
            <button
              disabled={selected.size === 0}
              onClick={() => applyMutation.mutate()}
            >
              Re-open URLs
            </button>
          </div>
        )}
        {filter === "applied" && selectedJob && (
          <button onClick={() => markRejected(selectedJob.job_id)}>
            Mark rejected
          </button>
        )}
        <div className="table-area">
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
        onUpdated={() => {
          // A changed Status can move the job to another tab.
          qc.invalidateQueries({ queryKey: ["pipeline"] });
          if (selectedJob) handlePositionClick(selectedJob);
        }}
        onClose={() => setSelectedJob(null)}
      />
    </div>
  );
}
