import { RefreshCw } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { EmptyState } from "../../components/EmptyState";
import { Feedback } from "../../components/Feedback";
import { useAuth } from "../../context/AuthContext";
import { ApiError, api } from "../../services/api";
import type { AiTaskListItem, Job } from "../../types/platform";
import { humanize, shortId } from "../../utils/formatting";

function describeError(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "Something went wrong.";
}

function statusClass(status: string) {
  if (status === "awaiting_approval") {
    return "bg-amber-100 text-amber-700";
  }
  if (status === "completed") {
    return "bg-emerald-100 text-emerald-700";
  }
  if (status === "rejected" || status === "failed") {
    return "bg-rose-100 text-rose-700";
  }
  return "bg-linkedin-blue-light text-linkedin-blue";
}

function formatTime(value?: string | null) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString();
}

export function AiTasksPage() {
  const { session } = useAuth();
  const [tasks, setTasks] = useState<AiTaskListItem[]>([]);
  const [jobTitles, setJobTitles] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadTasks = useCallback(async () => {
    if (!session) return;
    setBusy(true);
    setError(null);
    try {
      const result = await api.listAiTasks(session.id, session.token);
      setTasks(result);

      const uniqueJobIds = Array.from(new Set(result.map((task) => task.job_id))).filter(
        Boolean,
      );
      const missing = uniqueJobIds.filter((jobId) => !jobTitles[jobId]);
      if (missing.length > 0) {
        const responses = await Promise.allSettled(
          missing.map((jobId) => api.getJob(jobId, session.token)),
        );
        const next: Record<string, string> = {};
        responses.forEach((response) => {
          if (response.status === "fulfilled") {
            const job: Job = response.value;
            next[job.job_id] = job.title;
          }
        });
        if (Object.keys(next).length > 0) {
          setJobTitles((prev) => ({ ...prev, ...next }));
        }
      }
    } catch (loadError) {
      setTasks([]);
      setError(describeError(loadError));
    } finally {
      setBusy(false);
    }
  }, [jobTitles, session]);

  useEffect(() => {
    void loadTasks();
  }, [loadTasks]);

  useEffect(() => {
    const timer = window.setInterval(() => {
      void loadTasks();
    }, 10000);
    return () => window.clearInterval(timer);
  }, [loadTasks]);

  const rows = useMemo(
    () =>
      tasks.map((task) => ({
        ...task,
        jobLabel: jobTitles[task.job_id] ?? shortId(task.job_id),
      })),
    [jobTitles, tasks],
  );

  return (
    <div className="grid gap-6">
      <section className="linkedin-card p-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <p className="text-xs font-bold uppercase text-linkedin-blue">AI Copilot</p>
            <h1 className="mt-1 text-2xl font-bold text-linkedin-text">AI tasks</h1>
            <p className="mt-2 text-sm font-semibold text-linkedin-muted">
              Track shortlist workflows and open task details.
            </p>
          </div>
          <button className="linkedin-secondary min-h-10 px-4" onClick={() => void loadTasks()} type="button">
            <RefreshCw className={`h-4 w-4 ${busy ? "animate-spin" : ""}`} />
            Refresh
          </button>
        </div>
      </section>

      <Feedback message={error} tone="error" />

      <section className="linkedin-card p-5">
        {rows.length === 0 ? (
          <EmptyState>No AI tasks yet. Trigger one from a job posting.</EmptyState>
        ) : (
          <div className="grid gap-3">
            {rows.map((task) => (
              <Link
                className="grid gap-3 rounded-lg border border-linkedin-border bg-white p-4 transition hover:border-linkedin-blue"
                key={task.task_id}
                to={`/recruiter/ai/${task.task_id}`}
              >
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <p className="text-sm font-bold text-linkedin-text">{humanize(task.task_type)}</p>
                    <p className="text-xs font-semibold text-linkedin-muted">
                      Task {shortId(task.task_id)}
                    </p>
                  </div>
                  <span
                    className={`rounded-full px-3 py-1 text-xs font-bold ${statusClass(task.status)}`}
                  >
                    {humanize(task.status)}
                  </span>
                </div>

                <div className="grid grid-cols-2 gap-3 text-sm max-md:grid-cols-1">
                  <p className="font-semibold text-linkedin-muted">
                    Job: <span className="text-linkedin-text">{task.jobLabel}</span>
                  </p>
                  <p className="font-semibold text-linkedin-muted">
                    Current step:{" "}
                    <span className="text-linkedin-text">{humanize(task.current_step)}</span>
                  </p>
                  <p className="font-semibold text-linkedin-muted">
                    Created: <span className="text-linkedin-text">{formatTime(task.created_at)}</span>
                  </p>
                  <p className="font-semibold text-linkedin-muted">
                    Updated: <span className="text-linkedin-text">{formatTime(task.updated_at)}</span>
                  </p>
                </div>
              </Link>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
