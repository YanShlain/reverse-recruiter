import { useEffect, useState } from "react";
import { api, type PipelineJob } from "../api/client";
import { formatGrowth } from "./JobTable";

interface Props {
  job: PipelineJob | null;
  onUpdated: () => void;
  onClose: () => void;
}

const STAGES = ["applied", "screening", "interview", "offer", "hired", "withdrawn"];

/** Lifecycle states (the Status column). "applied" = CV sent to this position. */
const STATUSES: [string, string][] = [
  ["in_progress", "In progress"],
  ["applied", "Applied (CV sent)"],
  ["skipped", "Skipped"],
  ["rejected", "Rejected"],
];

export function DetailsPanel({ job, onUpdated, onClose }: Props) {
  const [notes, setNotes] = useState("");
  const [withWhom, setWithWhom] = useState("");
  const [type, setType] = useState("other");

  useEffect(() => {
    if (!job) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [job, onClose]);

  if (!job) return null;

  const addInterview = async () => {
    await api.addInterview(job.job_id, {
      datetime: new Date().toISOString(),
      with_whom: withWhom,
      interview_type: type,
      notes,
    });
    setNotes("");
    setWithWhom("");
    onUpdated();
  };

  const updateStatus = async (status: string) => {
    await api.updateJob(job.job_id, { lifecycle_status: status });
    onUpdated();
  };

  const updateStage = async (stage: string) => {
    await api.updateJob(job.job_id, { progress_stage: stage });
    onUpdated();
  };

  return (
    <div className="details-panel" data-testid="details-panel">
      <button
        className="close-btn"
        data-testid="details-close"
        aria-label="Close details"
        title="Close (Esc)"
        onClick={onClose}
      >
        ×
      </button>
      <h3>
        {job.position} — {job.company}
      </h3>
      <p>
        {job.location} · {job.work_type} · Score {job.match_score?.toFixed(1) ?? "—"}
      </p>
      {job.top_applicant && (
        <p>
          <span className="badge" data-testid="top-applicant-tag">
            Top applicant
          </span>{" "}
          LinkedIn says you'd be a top applicant
        </p>
      )}
      <p data-testid="details-growth">
        2-year growth: {formatGrowth(job.headcount_growth_pct) ?? "—"}
        {job.fast_growing && (
          <>
            {" "}
            <span className="badge" data-testid="fast-growing-tag">
              Fast growing
            </span>
          </>
        )}
      </p>
      <label className="details-field">
        Status{" "}
        <select
          data-testid="details-status"
          value={job.lifecycle_status ?? ""}
          onChange={(e) => updateStatus(e.target.value)}
        >
          {!job.lifecycle_status && (
            <option value="" disabled>
              — not set —
            </option>
          )}
          {STATUSES.map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </label>{" "}
      <label>
        Progress stage{" "}
        <select
          value={job.progress_stage || "applied"}
          onChange={(e) => updateStage(e.target.value)}
        >
          {STAGES.map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>
      </label>
      <h4>Interview timeline</h4>
      <ul>
        {(job.interviews || []).map((ev) => (
          <li key={ev.id}>
            {new Date(ev.datetime).toLocaleString()} — {ev.interview_type} with{" "}
            {ev.with_whom || "—"}: {ev.notes || "(no notes)"}
          </li>
        ))}
      </ul>
      <div className="interview-form">
        <input
          placeholder="With whom"
          value={withWhom}
          onChange={(e) => setWithWhom(e.target.value)}
        />
        <select value={type} onChange={(e) => setType(e.target.value)}>
          <option value="phone">phone</option>
          <option value="video">video</option>
          <option value="onsite">onsite</option>
          <option value="technical">technical</option>
          <option value="behavioral">behavioral</option>
          <option value="other">other</option>
        </select>
        <input
          placeholder="Notes"
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
        />
        <button onClick={addInterview}>Add event</button>
      </div>
    </div>
  );
}
