import { useCallback, useEffect, useState } from "react";
import { FileText } from "lucide-react";
import { EmptyState } from "../components/EmptyState";
import { Feedback } from "../components/Feedback";
import { StatusPill } from "../components/StatusPill";
import { useAuth } from "../context/AuthContext";
import { ApiError, api } from "../services/api";
import type { ApplicationRecord } from "../types/platform";
import { formatDate, formatLocation, jobCompanyLabel, shortId } from "../utils/formatting";

function describeError(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "Something went wrong.";
}

type JobMeta = {
  title: string;
  location: string;
  company: string;
  recruiterId: string;
};

export function ApplicationsPage() {
  const { session } = useAuth();
  const [applications, setApplications] = useState<ApplicationRecord[]>([]);
  const [jobMeta, setJobMeta] = useState<Record<string, JobMeta>>({});
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    if (!session) return;
    setBusy(true);
    setMessage(null);
    try {
      const response = await api.applicationsByMember(session.id, session.token);
      setApplications(response.items);
      const ids = Array.from(new Set(response.items.map((item) => item.job_id))).slice(0, 20);
      const loaded = await Promise.allSettled(ids.map((id) => api.getJob(id, session.token)));
      const next: Record<string, JobMeta> = {};
      loaded.forEach((result) => {
        if (result.status === "fulfilled") {
          next[result.value.job_id] = {
            title: result.value.title,
            location: result.value.location,
            company: jobCompanyLabel(result.value),
            recruiterId: result.value.recruiter_id,
          };
        }
      });
      setJobMeta(next);
    } catch (error) {
      setMessage(describeError(error));
    } finally {
      setBusy(false);
    }
  }, [session]);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <div className="grid gap-5">
      <section className="linkedin-card p-5">
        <div className="flex items-center justify-between gap-3">
          <div>
            <p className="text-xs font-bold uppercase text-linkedin-blue">Member</p>
            <h1 className="text-2xl font-bold text-linkedin-text">Applications</h1>
          </div>
          <FileText className="h-7 w-7 text-linkedin-blue" />
        </div>
      </section>

      <Feedback message={message} tone="error" />
      {busy ? (
        <p className="linkedin-card p-5 text-sm font-semibold text-linkedin-muted">
          Loading applications...
        </p>
      ) : null}

      <section className="grid gap-3">
        {applications.map((application) => {
          const meta = jobMeta[application.job_id];
          return (
            <article className="linkedin-card p-5" key={application.application_id}>
              <div className="flex items-start justify-between gap-4 max-sm:flex-col">
                <div>
                  <h2 className="text-lg font-bold text-linkedin-text">
                    {meta?.title ?? shortId(application.job_id)}
                  </h2>
                  <p className="mt-1 text-sm font-semibold text-linkedin-muted">
                    {meta
                      ? `${meta.company} · Recruiter ${shortId(meta.recruiterId)}`
                      : shortId(application.application_id)}
                  </p>
                  <p className="mt-2 text-sm text-linkedin-muted">
                    {meta?.location ? formatLocation(meta.location) : "Location not listed"}
                  </p>
                  <p className="mt-2 text-sm text-linkedin-muted">
                    Applied {formatDate(application.application_datetime)}
                  </p>
                </div>
                <StatusPill status={application.status} />
              </div>
              {application.cover_letter ? (
                <p className="mt-4 rounded bg-neutral-50 p-4 text-sm text-linkedin-muted">
                  {application.cover_letter}
                </p>
              ) : null}
            </article>
          );
        })}
        {applications.length === 0 && !busy ? (
          <EmptyState>No applications yet.</EmptyState>
        ) : null}
      </section>
    </div>
  );
}
