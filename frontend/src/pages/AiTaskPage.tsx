import { useCallback, useEffect, useState } from "react";
import { useParams, Link } from "react-router-dom";
import { ArrowLeft, Loader2 } from "lucide-react";
import { Feedback } from "../components/Feedback";
import { StatusPill } from "../components/StatusPill";
import { useAuth } from "../context/AuthContext";
import { ApiError, aiProgressUrl, api } from "../services/api";
import type { AiTaskResult, AiTaskStatus, MemberProfile } from "../types/platform";
import { humanize, shortId, truncate } from "../utils/formatting";

function describeError(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "Something went wrong.";
}

type AiProgressEvent = {
  task_id?: string;
  status?: string;
  step?: string;
  progress?: number;
  shortlist_size?: number;
};

export function AiTaskPage() {
  const { taskId } = useParams<{ taskId: string }>();
  const { session } = useAuth();

  const [status, setStatus] = useState<AiTaskStatus | null>(null);
  const [result, setResult] = useState<AiTaskResult | null>(null);
  const [profiles, setProfiles] = useState<Record<string, MemberProfile>>({});
  const [profilesLoading, setProfilesLoading] = useState(false);
  const [liveEvents, setLiveEvents] = useState<AiProgressEvent[]>([]);
  const [editedOutreach, setEditedOutreach] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [approvalMessage, setApprovalMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const refresh = useCallback(async () => {
    if (!taskId || !session) return;
    try {
      const s = await api.aiStatus(taskId, session.token);
      setStatus(s);
      if (
        s.status === "awaiting_approval" ||
        ["completed", "rejected", "failed"].includes(s.status)
      ) {
        const r = await api.aiResult(taskId, session.token);
        setResult(r);
        setEditedOutreach(r.outreach_draft ?? "");
      }
    } catch (err) {
      setError(describeError(err));
    }
  }, [taskId, session]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  // Resolve shortlist member IDs to names
  useEffect(() => {
    if (!result || !session) return;
    const ids = Array.from(
      new Set(
        result.shortlist
          .map((c) => String((c as Record<string, unknown>).member_id ?? ""))
          .filter(Boolean),
      ),
    ).slice(0, 10);
    if (ids.length === 0) return;
    setProfilesLoading(true);
    void Promise.allSettled(ids.map((id) => api.getMember(id, session.token))).then(
      (results) => {
        const next: Record<string, MemberProfile> = {};
        results.forEach((r) => {
          if (r.status === "fulfilled") next[r.value.member_id] = r.value;
        });
        setProfiles(next);
        setProfilesLoading(false);
      },
    );
  }, [result, session]);

  // WebSocket live updates
  useEffect(() => {
    if (!taskId) return undefined;
    const socket = new WebSocket(aiProgressUrl(taskId));
    const keepAlive = window.setInterval(() => {
      if (socket.readyState === WebSocket.OPEN) socket.send("ping");
    }, 10000);

    socket.onmessage = (event) => {
      try {
        const payload = JSON.parse(event.data) as AiProgressEvent;
        setLiveEvents((prev) => [...prev.slice(-9), payload]);
        if (
          payload.status === "awaiting_approval" ||
          (payload.status && ["completed", "rejected", "failed"].includes(payload.status))
        ) {
          void refresh();
        }
      } catch {
        setLiveEvents((prev) => [...prev.slice(-9), { step: String(event.data) }]);
      }
    };

    return () => {
      window.clearInterval(keepAlive);
      socket.close();
    };
  }, [taskId, refresh]);

  // Poll every 5 s while not terminal
  useEffect(() => {
    const terminal = new Set(["completed", "rejected", "failed"]);
    if (status && terminal.has(status.status)) return undefined;
    const timer = window.setInterval(() => void refresh(), 5000);
    return () => window.clearInterval(timer);
  }, [status, refresh]);

  const approve = async (decision: "approved" | "rejected") => {
    if (!taskId || !session) return;
    setBusy(true);
    setError(null);
    setApprovalMessage(null);
    try {
      await api.approveAiTask(
        taskId,
        session.id,
        decision,
        session.token,
        editedOutreach.trim() || undefined,
      );
      await refresh();
      setApprovalMessage(`AI output ${decision}.`);
    } catch (err) {
      setError(describeError(err));
    } finally {
      setBusy(false);
    }
  };

  if (!taskId) return null;

  return (
    <div className="mx-auto grid max-w-3xl gap-5">
      <div className="flex items-center gap-3">
        <Link
          className="flex items-center gap-1 text-sm font-semibold text-linkedin-blue hover:underline"
          to="/recruiter/dashboard"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to dashboard
        </Link>
      </div>

      <Feedback message={approvalMessage} />
      <Feedback message={error} tone="error" />

      {/* Metadata card */}
      <section className="linkedin-card p-5">
        <div className="mb-3 flex items-center justify-between gap-3">
          <div>
            <p className="text-xs font-bold uppercase text-linkedin-blue">AI Hiring Assistant</p>
            <h1 className="text-2xl font-bold text-linkedin-text">Task details</h1>
          </div>
          {status ? <StatusPill status={status.status} /> : <Loader2 className="h-5 w-5 animate-spin text-linkedin-muted" />}
        </div>
        {status ? (
          <dl className="grid grid-cols-2 gap-x-6 gap-y-2 text-sm max-sm:grid-cols-1">
            <div>
              <dt className="font-semibold text-linkedin-muted">Task ID</dt>
              <dd className="font-mono text-linkedin-text">{shortId(status.task_id)}</dd>
            </div>
            <div>
              <dt className="font-semibold text-linkedin-muted">Trace ID</dt>
              <dd className="font-mono text-linkedin-text">{shortId(status.trace_id)}</dd>
            </div>
            <div>
              <dt className="font-semibold text-linkedin-muted">Status</dt>
              <dd className="font-semibold text-linkedin-text">{humanize(status.status)}</dd>
            </div>
            <div>
              <dt className="font-semibold text-linkedin-muted">Current step</dt>
              <dd className="font-semibold text-linkedin-text">
                {humanize(status.current_step ?? "—")}
              </dd>
            </div>
          </dl>
        ) : null}
      </section>

      {/* Step timeline */}
      {status && status.step_results.length > 0 ? (
        <section className="linkedin-card p-5">
          <h2 className="mb-4 text-lg font-bold text-linkedin-text">Step timeline</h2>
          <ol className="grid gap-3">
            {status.step_results.map((step, i) => (
              <li className="flex gap-4" key={i}>
                <div className="flex flex-col items-center">
                  <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-linkedin-blue text-xs font-bold text-white">
                    {i + 1}
                  </span>
                  {i < status.step_results.length - 1 ? (
                    <span className="mt-1 h-full w-px bg-linkedin-border" />
                  ) : null}
                </div>
                <div className="pb-3">
                  <p className="font-semibold text-linkedin-text">{humanize(step.step ?? "")}</p>
                  {step.timestamp ? (
                    <p className="text-xs text-linkedin-muted">{step.timestamp}</p>
                  ) : null}
                  {step.result && typeof step.result === "object" ? (
                    <p className="mt-1 text-xs text-linkedin-muted">
                      {Object.entries(step.result as Record<string, unknown>)
                        .map(([k, v]) => `${humanize(k)}: ${String(v)}`)
                        .join(" · ")}
                    </p>
                  ) : null}
                </div>
              </li>
            ))}
          </ol>
        </section>
      ) : null}

      {/* Live WebSocket feed */}
      {liveEvents.length > 0 ? (
        <section className="linkedin-card p-5">
          <h2 className="mb-3 text-lg font-bold text-linkedin-text">Live updates</h2>
          <div className="grid gap-2 rounded-lg border border-linkedin-border bg-neutral-50 p-3">
            {liveEvents.map((ev, i) => (
              <div className="flex items-center justify-between gap-3 text-sm font-semibold" key={i}>
                <span className="text-linkedin-muted">{humanize(ev.step ?? ev.status)}</span>
                <span className="text-linkedin-text">
                  {ev.progress != null ? `${ev.progress}%` : humanize(ev.status)}
                </span>
              </div>
            ))}
          </div>
        </section>
      ) : null}

      {/* Shortlist */}
      {result && result.shortlist.length > 0 ? (
        <section className="linkedin-card p-5">
          <h2 className="mb-4 text-lg font-bold text-linkedin-text">Shortlisted candidates</h2>
          {profilesLoading ? (
            <p className="flex items-center gap-2 text-sm font-semibold text-linkedin-muted">
              <Loader2 className="h-4 w-4 animate-spin" />
              Resolving candidate names...
            </p>
          ) : null}
          <div className="grid gap-3">
            {result.shortlist.map((candidate, i) => {
              const memberId = String((candidate as Record<string, unknown>).member_id ?? "");
              const profile = profiles[memberId];
              const displayName = profile
                ? `${profile.first_name} ${profile.last_name}`
                : memberId
                  ? shortId(memberId)
                  : `Candidate ${i + 1}`;
              return (
                <div
                  className="flex items-center justify-between gap-3 rounded-lg border border-linkedin-border p-4"
                  key={`${memberId}-${i}`}
                >
                  <div>
                    <p className="font-bold text-linkedin-text">{displayName}</p>
                    {profile?.headline ? (
                      <p className="text-sm text-linkedin-muted">
                        {truncate(profile.headline, 80)}
                      </p>
                    ) : null}
                  </div>
                  <span className="shrink-0 rounded-full bg-linkedin-blue-light px-3 py-1 text-xs font-bold text-linkedin-blue">
                    Score{" "}
                    {String((candidate as Record<string, unknown>).match_score ?? "n/a")}
                  </span>
                </div>
              );
            })}
          </div>
        </section>
      ) : null}

      {/* Outreach draft + approval */}
      {result ? (
        <section className="linkedin-card p-5">
          <h2 className="mb-4 text-lg font-bold text-linkedin-text">Outreach draft</h2>
          <label className="linkedin-label">
            Review and edit before approving
            <textarea
              className="linkedin-textarea"
              disabled={status?.status !== "awaiting_approval"}
              onChange={(e) => setEditedOutreach(e.target.value)}
              rows={8}
              value={editedOutreach}
            />
          </label>
          <div className="mt-4 flex flex-wrap gap-3">
            <button
              className="linkedin-primary"
              disabled={busy || status?.status !== "awaiting_approval"}
              onClick={() => void approve("approved")}
              type="button"
            >
              {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
              Approve &amp; send
            </button>
            <button
              className="linkedin-secondary"
              disabled={busy || status?.status !== "awaiting_approval"}
              onClick={() => void approve("rejected")}
              type="button"
            >
              Reject
            </button>
          </div>
        </section>
      ) : null}
    </div>
  );
}
