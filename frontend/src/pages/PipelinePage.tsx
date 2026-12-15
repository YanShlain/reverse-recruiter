import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { api, type JobRow, type PipelineJob } from "../api/client";
import { DetailsPanel } from "../components/DetailsPanel";
import { JobTable } from "../components/JobTable";

export function PipelinePage() {
  const qc = useQueryClient();
  const [selectedJob, setSelectedJob] = useState<PipelineJob | null>(null);

  const query = useQuery({
    queryKey: ["pipeline"],
    queryFn: () => api.listPipeline(),
  });

  const rows: JobRow[] = useMemo(
    () => (query.data || []).map((j) => ({ ...j, salary: j.salary || "—" })),
    [query.data]
  );

  const openDetails = async (job: JobRow) => {
    setSelectedJob(job);
    try {
      const full = await api.getJob(job.job_id);
      setSelectedJob((prev) => (prev && prev.job_id === job.job_id ? full : prev));
    } catch {
      setSelectedJob((prev) => (prev && prev.job_id === job.job_id ? job : prev));
    }
  };

  return (
    <div className={selectedJob ? "page split with-details pipeline-page" : "page split pipeline-page"}>
      <div className="main-pane fill">
        <h1>Pipeline</h1>
        {query.isLoading && <p>Loading…</p>}
        {query.isError && <p role="alert">{query.error.message}</p>}
        <div data-testid="results-table" className="table-area">
          <JobTable rows={rows} onStatusClick={openDetails} showDate />
        </div>
      </div>
      <DetailsPanel
        job={selectedJob}
        onUpdated={() => {
          qc.invalidateQueries({ queryKey: ["pipeline"] });
          if (selectedJob) openDetails(selectedJob);
        }}
        onClose={() => setSelectedJob(null)}
      />
    </div>
  );
}
