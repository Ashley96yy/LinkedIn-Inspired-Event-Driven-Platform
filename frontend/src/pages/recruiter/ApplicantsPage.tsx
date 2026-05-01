import { useCallback, useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { EmptyState } from "../../components/EmptyState";
import { Feedback } from "../../components/Feedback";
import { StatusPill } from "../../components/StatusPill";
import { useAuth } from "../../context/AuthContext";
import { ApiError, api } from "../../services/api";
import type { ApplicationRecord, MemberProfile } from "../../types/platform";
import { humanize, shortId } from "../../utils/formatting";

const applicationStatuses = ["reviewing", "interview", "offer", "rejected"];

function describeError(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "Something went wrong.";
}

export function ApplicantsPage() {
  const { jobId } = useParams<{ jobId: string }>();
  const { session } = useAuth();

  const [jobTitle, setJobTitle] = useState<string>("");
  const [applications, setApplications] = useState<ApplicationRecord[]>([]);
  const [members, setMembers] = useState<Record<string, MemberProfile>>({});
  const [noteInputs, setNoteInputs] = useState<Record<string, string>>({});
  const [noteBusy, setNoteBusy] = useState<Record<string, boolean>>({});
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const loadApplications = useCallback(async () => {
    if (!session || !jobId) return;
    const [applicationResult, jobResult] = await Promise.all([
      api.applicationsByJob(jobId, session.token),
      api.getJob(jobId, session.token),
    ]);

    setApplications(applicationResult.items);
    setJobTitle(jobResult.title);

    const missing = Array.from(
      new Set(applicationResult.items.map((application) => application.member_id)),
    ).slice(0, 30);

    if (missing.length > 0) {
      const loaded = await Promise.allSettled(
        missing.map((memberId) => api.getMember(memberId, session.token)),
      );
      const next: Record<string, MemberProfile> = {};
      loaded.forEach((result) => {
        if (result.status === "fulfilled") next[result.value.member_id] = result.value;
      });
      setMembers((current) => ({ ...current, ...next }));
    }
  }, [jobId, session]);

  useEffect(() => {
    if (!jobId) return;
    setBusy(true);
    setError(null);
    void loadApplications()
      .catch((loadError) => setError(describeError(loadError)))
      .finally(() => setBusy(false));
  }, [jobId, loadApplications]);

  const updateStatus = async (applicationId: string, status: string) => {
    if (!session || !jobId) return;
    setBusy(true);
    setMessage(null);
    setError(null);
    try {
      await api.updateApplicationStatus(
        applicationId,
        status,
        session.id,
        session.token,
        `Updated from recruiter dashboard to ${status}`,
      );
      await loadApplications();
      setMessage("Application status updated.");
    } catch (statusError) {
      setError(describeError(statusError));
    } finally {
      setBusy(false);
    }
  };

  const addNote = async (applicationId: string) => {
    if (!session) return;
    const note = noteInputs[applicationId]?.trim();
    if (!note) return;
    setNoteBusy((prev) => ({ ...prev, [applicationId]: true }));
    try {
      await api.addApplicationNote(applicationId, session.id, note, session.token);
      setNoteInputs((prev) => ({ ...prev, [applicationId]: "" }));
      setMessage("Note added.");
      await loadApplications();
    } catch (noteError) {
      setError(describeError(noteError));
    } finally {
      setNoteBusy((prev) => ({ ...prev, [applicationId]: false }));
    }
  };

  return (
    <div className="grid gap-6">
      <section className="linkedin-card p-6">
        <p className="text-xs font-bold uppercase text-linkedin-blue">Applicant Pipeline</p>
        <h1 className="mt-1 text-2xl font-bold text-linkedin-text">Applicants</h1>
        <p className="mt-2 text-sm font-semibold text-linkedin-muted">
          {jobTitle || `Job ${shortId(jobId)}`}
        </p>
      </section>

      <Feedback message={message} />
      <Feedback message={error} tone="error" />
      {busy ? (
        <p className="linkedin-card p-5 text-sm font-semibold text-linkedin-muted">
          Loading applicants...
        </p>
      ) : null}

      <section className="linkedin-card p-5">
        <div className="mb-4 flex items-center justify-between gap-3">
          <h2 className="text-xl font-bold text-linkedin-text">Applicants</h2>
          {jobTitle ? <span className="text-sm font-semibold text-linkedin-muted">{jobTitle}</span> : null}
        </div>
        <div className="grid gap-3">
          {applications.map((application) => {
            const member = members[application.member_id];
            return (
              <article
                className="grid grid-cols-[minmax(180px,1fr)_auto_minmax(240px,0.9fr)] items-start gap-4 rounded-lg border border-linkedin-border p-4 max-lg:grid-cols-1"
                key={application.application_id}
              >
                <div>
                  <h3 className="font-bold text-linkedin-text">
                    {member
                      ? `${member.first_name} ${member.last_name}`
                      : shortId(application.member_id)}
                  </h3>
                  <p className="mt-1 text-sm font-semibold text-linkedin-muted">
                    {member?.headline ?? shortId(application.application_id)}
                  </p>
                  <div className="mt-3 flex flex-wrap gap-2">
                    {(member?.skills ?? []).slice(0, 5).map((skill) => (
                      <span
                        className="rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-bold text-linkedin-success"
                        key={skill}
                      >
                        {skill}
                      </span>
                    ))}
                  </div>
                </div>
                <StatusPill status={application.status} />
                <div className="flex flex-wrap justify-end gap-2 max-lg:justify-start">
                  {applicationStatuses.map((status) => (
                    <button
                      className="linkedin-secondary min-h-9 px-3 text-xs"
                      disabled={busy || application.status === status}
                      key={status}
                      onClick={() => void updateStatus(application.application_id, status)}
                      type="button"
                    >
                      {humanize(status)}
                    </button>
                  ))}
                </div>
                <div className="col-span-full mt-1 flex gap-2">
                  <input
                    className="linkedin-input flex-1 text-xs"
                    onChange={(e) =>
                      setNoteInputs((prev) => ({
                        ...prev,
                        [application.application_id]: e.target.value,
                      }))
                    }
                    placeholder="Add a recruiter note..."
                    value={noteInputs[application.application_id] ?? ""}
                  />
                  <button
                    className="linkedin-primary min-h-9 px-3 text-xs"
                    disabled={
                      noteBusy[application.application_id] ||
                      !noteInputs[application.application_id]?.trim()
                    }
                    onClick={() => void addNote(application.application_id)}
                    type="button"
                  >
                    Add note
                  </button>
                </div>
              </article>
            );
          })}
          {applications.length === 0 ? (
            <EmptyState>No applications for this job yet.</EmptyState>
          ) : null}
        </div>
      </section>
    </div>
  );
}
