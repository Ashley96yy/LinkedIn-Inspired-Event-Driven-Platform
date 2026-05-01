import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { Loader2, Plus, Sparkles, X } from "lucide-react";
import { Link } from "react-router-dom";
import { BarChart, LineChart, MetricTile } from "../components/Charts";
import { EmptyState } from "../components/EmptyState";
import { Feedback } from "../components/Feedback";
import { StatusPill } from "../components/StatusPill";
import { performanceCharts } from "../data/performance";
import { useAuth } from "../context/AuthContext";
import { ApiError, aiProgressUrl, api } from "../services/api";
import type {
  AiTaskResult,
  AiTaskStatus,
  AiTaskSummary,
  ApplicationRecord,
  Funnel,
  Job,
  MemberProfile,
  RecruiterDashboard,
} from "../types/platform";
import {
  formatLocation,
  formatNumber,
  humanize,
  jobCompanyLabel,
  shortId,
  truncate,
} from "../utils/formatting";

const applicationStatuses = ["reviewing", "interview", "offer", "rejected"];

type AiProgressEvent = {
  task_id?: string;
  status?: string;
  step?: string;
  progress?: number;
  shortlist_size?: number;
};

function describeError(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "Something went wrong.";
}

export function RecruiterDashboardPage() {
  const { session } = useAuth();
  const [jobs, setJobs] = useState<Job[]>([]);
  const [selectedJob, setSelectedJob] = useState<Job | null>(null);
  const [applications, setApplications] = useState<ApplicationRecord[]>([]);
  const [members, setMembers] = useState<Record<string, MemberProfile>>({});
  const [dashboard, setDashboard] = useState<RecruiterDashboard | null>(null);
  const [funnel, setFunnel] = useState<Funnel | null>(null);
  const [aiTask, setAiTask] = useState<AiTaskSummary | null>(null);
  const [aiStatus, setAiStatus] = useState<AiTaskStatus | null>(null);
  const [aiResult, setAiResult] = useState<AiTaskResult | null>(null);
  const [aiEvents, setAiEvents] = useState<AiProgressEvent[]>([]);
  const [editedOutreach, setEditedOutreach] = useState("");
  const [showCreateJob, setShowCreateJob] = useState(false);
  const [noteInputs, setNoteInputs] = useState<Record<string, string>>({});
  const [noteBusy, setNoteBusy] = useState<Record<string, boolean>>({});
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const loadAnalytics = useCallback(async () => {
    if (!session) return;
    const result = await api.recruiterDashboard(session.id, session.token);
    setDashboard(result);
  }, [session]);

  const loadApplicationsForJob = useCallback(
    async (jobId: string) => {
      if (!session) return;
      const [applicationResult, funnelResult] = await Promise.all([
        api.applicationsByJob(jobId, session.token),
        api.funnel(jobId, session.token),
      ]);
      setApplications(applicationResult.items);
      setFunnel(funnelResult);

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
    },
    [session],
  );

  const load = useCallback(async () => {
    if (!session) return;
    setBusy(true);
    setError(null);
    try {
      const [jobsResult, analyticsResult] = await Promise.allSettled([
        api.jobsByRecruiter(session.id, session.token),
        api.recruiterDashboard(session.id, session.token),
      ]);

      let nextError: string | null = null;

      if (jobsResult.status === "fulfilled") {
        setJobs(jobsResult.value);
        const first = jobsResult.value[0] ?? null;
        setSelectedJob(first);
        if (first) {
          try {
            await loadApplicationsForJob(first.job_id);
          } catch (applicationsError) {
            setApplications([]);
            setFunnel(null);
            nextError = describeError(applicationsError);
          }
        } else {
          setApplications([]);
          setFunnel(null);
        }
      } else {
        setJobs([]);
        setSelectedJob(null);
        setApplications([]);
        setFunnel(null);
        nextError = describeError(jobsResult.reason);
      }

      if (analyticsResult.status === "fulfilled") {
        setDashboard(analyticsResult.value);
      } else {
        setDashboard(null);
        nextError =
          nextError ??
          "Recruiter analytics could not be loaded, but job management is still available.";
      }

      setError(nextError);
    } finally {
      setBusy(false);
    }
  }, [loadApplicationsForJob, session]);

  useEffect(() => {
    void load();
  }, [load]);

  const refreshAi = useCallback(
    async (taskId: string) => {
      if (!session) return;
      const status = await api.aiStatus(taskId, session.token);
      setAiStatus(status);
      if (
        status.status === "awaiting_approval" ||
        ["completed", "rejected", "failed"].includes(status.status)
      ) {
        const result = await api.aiResult(taskId, session.token);
        setAiResult(result);
        setEditedOutreach(result.outreach_draft ?? "");
      }
    },
    [session],
  );

  useEffect(() => {
    if (!aiTask) return undefined;
    const socket = new WebSocket(aiProgressUrl(aiTask.task_id));
    const keepAlive = window.setInterval(() => {
      if (socket.readyState === WebSocket.OPEN) socket.send("ping");
    }, 10000);

    socket.onopen = () => socket.send("subscribe");
    socket.onmessage = (event) => {
      try {
        const payload = JSON.parse(event.data) as AiProgressEvent;
        setAiEvents((current) => [...current.slice(-5), payload]);
        if (payload.status === "awaiting_approval") {
          void refreshAi(aiTask.task_id);
        }
      } catch {
        setAiEvents((current) => [...current.slice(-5), { step: String(event.data) }]);
      }
    };
    socket.onerror = () => setError("AI progress stream disconnected.");

    return () => {
      window.clearInterval(keepAlive);
      socket.close();
    };
  }, [aiTask, refreshAi]);

  useEffect(() => {
    if (!aiTask) return undefined;
    const terminal = new Set(["completed", "rejected", "failed"]);
    void refreshAi(aiTask.task_id).catch((statusError) => setError(describeError(statusError)));
    const timer = window.setInterval(() => {
      if (aiStatus && terminal.has(aiStatus.status)) return;
      void refreshAi(aiTask.task_id).catch((statusError) => setError(describeError(statusError)));
    }, 4000);
    return () => window.clearInterval(timer);
  }, [aiStatus, aiTask, refreshAi]);

  const chooseJob = async (job: Job) => {
    setSelectedJob(job);
    setError(null);
    setMessage(null);
    try {
      await loadApplicationsForJob(job.job_id);
    } catch (chooseError) {
      setError(describeError(chooseError));
    }
  };

  const updateStatus = async (applicationId: string, status: string) => {
    if (!session || !selectedJob) return;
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
      await Promise.all([loadApplicationsForJob(selectedJob.job_id), loadAnalytics()]);
      setMessage("Application status updated.");
    } catch (statusError) {
      setError(describeError(statusError));
    } finally {
      setBusy(false);
    }
  };

  const triggerAi = async () => {
    if (!session || !selectedJob) return;
    setBusy(true);
    setMessage(null);
    setError(null);
    setAiTask(null);
    setAiStatus(null);
    setAiResult(null);
    setAiEvents([]);
    try {
      const task = await api.submitAiTask(selectedJob.job_id, session.id, session.token);
      setAiTask(task);
      setMessage(`AI shortlist task ${shortId(task.task_id)} queued.`);
    } catch (taskError) {
      setError(describeError(taskError));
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
    } catch (noteError) {
      setError(describeError(noteError));
    } finally {
      setNoteBusy((prev) => ({ ...prev, [applicationId]: false }));
    }
  };

  const createJob = async (payload: Parameters<typeof api.createJob>[0]) => {
    if (!session) return;
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      await api.createJob(payload, session.token);
      setShowCreateJob(false);
      setMessage("Job posted successfully.");
      await load();
    } catch (createError) {
      setError(describeError(createError));
    } finally {
      setBusy(false);
    }
  };

  const closeJob = async (jobId: string) => {
    if (!session) return;
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      await api.closeJob(jobId, session.token);
      setMessage("Job closed.");
      await load();
    } catch (closeError) {
      setError(describeError(closeError));
    } finally {
      setBusy(false);
    }
  };

  const approveAi = async (decision: "approved" | "rejected") => {
    if (!session || !aiTask) return;
    setBusy(true);
    setMessage(null);
    setError(null);
    try {
      await api.approveAiTask(
        aiTask.task_id,
        session.id,
        decision,
        session.token,
        editedOutreach.trim() || undefined,
      );
      await refreshAi(aiTask.task_id);
      setMessage(`AI output ${decision}.`);
    } catch (approvalError) {
      setError(describeError(approvalError));
    } finally {
      setBusy(false);
    }
  };

  const analyticsCharts = useMemo(
    () => ({
      topApplications:
        dashboard?.top_jobs_by_applications.map((job) => ({
          label: job.title,
          value: job.applications,
        })) ?? [],
      lowTraction:
        dashboard?.low_traction_jobs.map((job) => ({
          label: job.title,
          value: job.applications,
        })) ?? [],
      city:
        dashboard?.city_distribution.map((city) => ({
          label: [city.city, city.state].filter(Boolean).join(", "),
          value: city.applications,
        })) ?? [],
      clicks:
        dashboard?.clicks_per_job.map((job) => ({
          label: job.title,
          value: job.clicks,
        })) ?? [],
    }),
    [dashboard],
  );

  return (
    <div className="grid gap-6">
      <section className="grid grid-cols-3 gap-4 max-md:grid-cols-1">
        <MetricTile label="Posted jobs" value={formatNumber(jobs.length)} />
        <MetricTile
          label="Applicants"
          subtext={selectedJob?.title ?? "Select a job"}
          value={formatNumber(selectedJob?.applicants_count)}
        />
        <MetricTile
          label="View to apply"
          subtext="Selected job funnel"
          value={`${funnel?.view_to_apply_pct ?? 0}%`}
        />
      </section>

      <Feedback message={message} />
      <Feedback message={error} tone="error" />
      {busy ? (
        <p className="linkedin-card p-5 text-sm font-semibold text-linkedin-muted">
          Loading recruiter workspace...
        </p>
      ) : null}

      <section className="grid grid-cols-[minmax(0,0.78fr)_minmax(380px,0.52fr)] gap-6 max-xl:grid-cols-1">
        <div className="grid gap-6">
          <section className="linkedin-card p-5">
            <div className="mb-4 flex items-center justify-between gap-3">
              <div>
                <p className="text-xs font-bold uppercase text-linkedin-blue">
                  Recruiter Dashboard
                </p>
                <h1 className="text-2xl font-bold text-linkedin-text">
                  Posted jobs
                </h1>
              </div>
              <div className="flex items-center gap-3">
                <span className="text-sm font-semibold text-linkedin-muted">
                  {jobs.length} jobs
                </span>
                <button
                  className="linkedin-primary min-h-9 px-4 text-sm"
                  onClick={() => setShowCreateJob(true)}
                  type="button"
                >
                  <Plus className="h-4 w-4" />
                  Post a job
                </button>
              </div>
            </div>
            <div className="grid gap-3">
              {jobs.map((job) => (
                <button
                  className={`grid gap-3 rounded-lg border p-4 text-left transition ${
                    selectedJob?.job_id === job.job_id
                      ? "border-linkedin-blue bg-linkedin-blue-light"
                      : "border-linkedin-border bg-white hover:border-linkedin-blue"
                  }`}
                  key={job.job_id}
                  onClick={() => void chooseJob(job)}
                  type="button"
                >
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <h2 className="font-bold text-linkedin-text">{job.title}</h2>
                      <p className="text-sm font-semibold text-linkedin-muted">
                        {jobCompanyLabel(job)}
                      </p>
                      <p className="text-xs font-semibold text-linkedin-muted">
                        Recruiter {shortId(job.recruiter_id)} · {formatLocation(job.location)}
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      <StatusPill status={job.status} />
                      {job.status === "open" ? (
                        <button
                          className="linkedin-ghost min-h-7 px-2 text-xs"
                          disabled={busy}
                          onClick={(e) => {
                            e.stopPropagation();
                            void closeJob(job.job_id);
                          }}
                          title="Close this job"
                          type="button"
                        >
                          <X className="h-3.5 w-3.5" />
                        </button>
                      ) : null}
                    </div>
                  </div>
                  <p className="text-sm text-linkedin-muted">
                    {truncate(job.description, 130)}
                  </p>
                  <div className="flex flex-wrap gap-3 text-xs font-bold text-linkedin-muted">
                    <span>{formatNumber(job.applicants_count)} applicants</span>
                    <span>{formatNumber(job.views_count)} views</span>
                    <span>{humanize(job.work_mode)}</span>
                  </div>
                </button>
              ))}
              {jobs.length === 0 ? (
                <EmptyState>No jobs returned for this recruiter.</EmptyState>
              ) : null}
            </div>
          </section>

          <section className="linkedin-card p-5">
            <div className="mb-4 flex items-center justify-between gap-3">
              <h2 className="text-xl font-bold text-linkedin-text">Applicants</h2>
              {selectedJob ? (
                <span className="text-sm font-semibold text-linkedin-muted">
                  {selectedJob.title}
                </span>
              ) : null}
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

        <aside className="grid gap-6 self-start">
          <section className="linkedin-card p-5">
            <div className="mb-4 flex items-center justify-between gap-3">
              <div>
                <h2 className="text-xl font-bold text-linkedin-text">AI shortlist</h2>
                {aiTask ? (
                  <p className="text-sm font-semibold text-linkedin-muted">
                    Task {shortId(aiTask.task_id)}
                  </p>
                ) : null}
              </div>
              {aiStatus ? <StatusPill status={aiStatus.status} /> : null}
            </div>
            <div className="grid gap-4">
              <button
                className="linkedin-primary"
                disabled={busy || !selectedJob}
                onClick={() => void triggerAi()}
                type="button"
              >
                {busy ? <Loader2 className="h-5 w-5 animate-spin" /> : <Sparkles className="h-5 w-5" />}
                Trigger AI shortlist
              </button>
              {aiTask ? (
                <Link
                  className="linkedin-secondary min-h-10 px-4"
                  to={`/recruiter/ai/${aiTask.task_id}`}
                >
                  Open task details
                </Link>
              ) : null}
              {aiEvents.length > 0 ? (
                <div className="grid gap-2 rounded-lg border border-linkedin-border bg-neutral-50 p-3">
                  {aiEvents.map((event, index) => (
                    <div
                      className="flex items-center justify-between gap-3 text-sm font-semibold"
                      key={`${event.step}-${index}`}
                    >
                      <span className="text-linkedin-muted">
                        {humanize(event.step ?? event.status)}
                      </span>
                      <span className="text-linkedin-text">
                        {event.progress != null ? `${event.progress}%` : humanize(event.status)}
                      </span>
                    </div>
                  ))}
                </div>
              ) : null}
              {aiResult ? (
                <>
                  <div className="grid gap-2">
                    {aiResult.shortlist.slice(0, 6).map((candidate, index) => (
                      <div
                        className="flex items-center justify-between gap-3 rounded-lg border border-linkedin-border p-3"
                        key={`${candidate.member_id}-${index}`}
                      >
                        <div>
                          <p className="font-bold text-linkedin-text">
                            {String(candidate.member_id ?? `Candidate ${index + 1}`)}
                          </p>
                          <p className="text-sm font-semibold text-linkedin-muted">
                            Score {String(candidate.match_score ?? "n/a")}
                          </p>
                        </div>
                      </div>
                    ))}
                    {aiResult.shortlist.length === 0 ? (
                      <EmptyState>No AI shortlist returned yet.</EmptyState>
                    ) : null}
                  </div>
                  <label className="linkedin-label">
                    Outreach draft
                    <textarea
                      className="linkedin-textarea"
                      onChange={(event) => setEditedOutreach(event.target.value)}
                      rows={7}
                      value={editedOutreach}
                    />
                  </label>
                  <div className="flex flex-wrap gap-3">
                    <button
                      className="linkedin-primary"
                      disabled={busy || aiStatus?.status !== "awaiting_approval"}
                      onClick={() => void approveAi("approved")}
                      type="button"
                    >
                      Approve
                    </button>
                    <button
                      className="linkedin-secondary"
                      disabled={busy || aiStatus?.status !== "awaiting_approval"}
                      onClick={() => void approveAi("rejected")}
                      type="button"
                    >
                      Reject
                    </button>
                  </div>
                </>
              ) : null}
            </div>
          </section>

          <section className="linkedin-card p-5">
            <div className="mb-4 flex items-center justify-between">
              <h2 className="text-xl font-bold text-linkedin-text">Selected job funnel</h2>
              {funnel ? (
                <span className="text-sm font-semibold text-linkedin-muted">
                  {funnel.window_days} days
                </span>
              ) : null}
            </div>
            {funnel ? (
              <div className="grid grid-cols-3 gap-3 max-sm:grid-cols-1">
                <MetricTile label="Views" value={formatNumber(funnel.views)} />
                <MetricTile label="Saves" value={formatNumber(funnel.saves)} />
                <MetricTile
                  label="Applications"
                  value={formatNumber(funnel.applications)}
                />
              </div>
            ) : (
              <EmptyState>Select a job to load funnel data.</EmptyState>
            )}
          </section>
        </aside>
      </section>

      <section>
        <div className="mb-4">
          <p className="text-xs font-bold uppercase text-linkedin-blue">
            Mandatory Performance Bar Charts
          </p>
          <h2 className="text-2xl font-bold text-linkedin-text">
            B vs B+S vs B+S+K vs Optimizations
          </h2>
        </div>
        <div className="grid grid-cols-2 gap-4 max-lg:grid-cols-1">
          {performanceCharts.map((chart) => (
            <BarChart
              data={chart.data}
              key={chart.title}
              subtitle={chart.subtitle}
              title={chart.title}
            />
          ))}
        </div>
      </section>

      <section className="grid grid-cols-2 gap-4 max-lg:grid-cols-1">
        <BarChart title="Top jobs by applications" data={analyticsCharts.topApplications} />
        <BarChart title="Low traction jobs" data={analyticsCharts.lowTraction} />
        <BarChart title="City-wise applications" data={analyticsCharts.city} />
        <BarChart title="Clicks per job" data={analyticsCharts.clicks} />
        <LineChart
          data={
            dashboard?.saves_per_day.map((d) => ({ label: d.date, value: d.saves })) ?? []
          }
          subtitle={`${dashboard?.window_days ?? 30} days`}
          title="Saved jobs per day"
        />
      </section>

      {showCreateJob && session ? (
        <CreateJobModal
          busy={busy}
          onClose={() => setShowCreateJob(false)}
          onCreate={createJob}
        />
      ) : null}
    </div>
  );
}

// ── Create Job Modal ──────────────────────────────────────────────────────────

interface CreateJobModalProps {
  busy: boolean;
  onCreate: (payload: Parameters<typeof api.createJob>[0]) => void;
  onClose: () => void;
}

const employmentTypes = [
  { value: "full_time", label: "Full time" },
  { value: "part_time", label: "Part time" },
  { value: "contract", label: "Contract" },
  { value: "internship", label: "Internship" },
];
const workModes = [
  { value: "remote", label: "Remote" },
  { value: "hybrid", label: "Hybrid" },
  { value: "onsite", label: "Onsite" },
];

const JOB_LOCATIONS = [
  "San Jose, CA",
  "San Francisco, CA",
  "Santa Clara, CA",
  "Sunnyvale, CA",
  "Mountain View, CA",
  "Palo Alto, CA",
  "Fremont, CA",
  "Oakland, CA",
  "Berkeley, CA",
  "Los Angeles, CA",
  "Seattle, WA",
  "New York, NY",
  "Austin, TX",
  "Remote",
  "Hybrid - Bay Area",
  "United States",
];

const JOB_INDUSTRIES = [
  "Technology",
  "Software / IT Services",
  "Data Analytics",
  "Artificial Intelligence",
  "Cybersecurity",
  "Cloud Computing",
  "Finance",
  "Healthcare",
  "Education",
  "E-commerce",
  "Consulting",
  "Telecommunications",
  "Manufacturing",
  "Media",
  "Government",
  "Nonprofit",
];

const JOB_SKILL_GROUPS: { group: string; skills: string[] }[] = [
  {
    group: "Programming",
    skills: ["Python", "Java", "JavaScript", "TypeScript", "C++", "SQL"],
  },
  {
    group: "Frontend",
    skills: ["React", "HTML", "CSS", "Tailwind CSS"],
  },
  {
    group: "Backend",
    skills: ["FastAPI", "Flask", "Node.js", "REST APIs"],
  },
  {
    group: "Data",
    skills: ["Pandas", "NumPy", "Tableau", "Power BI", "Excel", "Snowflake", "ETL", "Airflow", "dbt"],
  },
  {
    group: "Cloud / DevOps",
    skills: ["AWS", "Docker", "Kubernetes", "Git", "CI/CD"],
  },
  {
    group: "AI / ML",
    skills: ["Machine Learning", "Deep Learning", "NLP", "TensorFlow", "PyTorch"],
  },
];

function CreateJobModal({ busy, onCreate, onClose }: CreateJobModalProps) {
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [location, setLocation] = useState("");
  const [locationOther, setLocationOther] = useState("");
  const [employmentType, setEmploymentType] = useState("full_time");
  const [workMode, setWorkMode] = useState("hybrid");
  const [industry, setIndustry] = useState("");
  const [industryOther, setIndustryOther] = useState("");
  const [skills, setSkills] = useState<string[]>([]);
  const [customSkill, setCustomSkill] = useState("");
  const [salaryMin, setSalaryMin] = useState("");
  const [salaryMax, setSalaryMax] = useState("");

  const addSkill = (value: string) => {
    const normalized = value.trim();
    if (!normalized) return;
    setSkills((prev) =>
      prev.some((s) => s.toLowerCase() === normalized.toLowerCase())
        ? prev
        : [...prev, normalized],
    );
  };

  const removeSkill = (value: string) => {
    setSkills((prev) => prev.filter((s) => s !== value));
  };

  const resolvedLocation = location === "other" ? locationOther.trim() : location;
  const resolvedIndustry = industry === "other" ? industryOther.trim() || undefined : industry || undefined;

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    onCreate({
      title: title.trim(),
      description: description.trim(),
      location: resolvedLocation,
      employment_type: employmentType,
      work_mode: workMode,
      industry: resolvedIndustry,
      skills_required: skills.length > 0 ? skills : undefined,
      salary_min: salaryMin ? Number(salaryMin) : undefined,
      salary_max: salaryMax ? Number(salaryMax) : undefined,
      salary_currency: "USD",
    });
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
      onClick={onClose}
    >
      <div
        className="linkedin-card max-h-[90vh] w-full max-w-xl overflow-y-auto p-6"
        onClick={(e) => e.stopPropagation()}
      >
        <h2 className="mb-5 text-xl font-bold text-linkedin-text">Post a job</h2>
        <form className="grid gap-4" onSubmit={handleSubmit}>
          <label className="linkedin-label">
            Job title *
            <input
              className="linkedin-input"
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g. Senior Software Engineer"
              required
              value={title}
            />
          </label>

          {/* Location */}
          <div className="grid gap-2">
            <label className="linkedin-label">
              Location *
              <select
                className="linkedin-input"
                onChange={(e) => {
                  setLocation(e.target.value);
                  setLocationOther("");
                }}
                required
                value={location}
              >
                <option disabled value="">
                  Select a location
                </option>
                {JOB_LOCATIONS.map((loc) => (
                  <option key={loc} value={loc}>
                    {loc}
                  </option>
                ))}
                <option value="other">Other (specify below)</option>
              </select>
            </label>
            {location === "other" && (
              <input
                autoFocus
                className="linkedin-input"
                onChange={(e) => setLocationOther(e.target.value)}
                placeholder="Enter custom location"
                required
                value={locationOther}
              />
            )}
          </div>

          <div className="grid grid-cols-2 gap-4">
            <label className="linkedin-label">
              Employment type *
              <select
                className="linkedin-input"
                onChange={(e) => setEmploymentType(e.target.value)}
                value={employmentType}
              >
                {employmentTypes.map((type) => (
                  <option key={type.value} value={type.value}>
                    {type.label}
                  </option>
                ))}
              </select>
            </label>
            <label className="linkedin-label">
              Work mode
              <select
                className="linkedin-input"
                onChange={(e) => setWorkMode(e.target.value)}
                value={workMode}
              >
                {workModes.map((mode) => (
                  <option key={mode.value} value={mode.value}>
                    {mode.label}
                  </option>
                ))}
              </select>
            </label>
          </div>

          {/* Industry */}
          <div className="grid gap-2">
            <label className="linkedin-label">
              Industry
              <select
                className="linkedin-input"
                onChange={(e) => {
                  setIndustry(e.target.value);
                  setIndustryOther("");
                }}
                value={industry}
              >
                <option value="">Select an industry</option>
                {JOB_INDUSTRIES.map((ind) => (
                  <option key={ind} value={ind}>
                    {ind}
                  </option>
                ))}
                <option value="other">Other (specify below)</option>
              </select>
            </label>
            {industry === "other" && (
              <input
                autoFocus
                className="linkedin-input"
                onChange={(e) => setIndustryOther(e.target.value)}
                placeholder="Optional — leave blank to skip"
                value={industryOther}
              />
            )}
          </div>

          {/* Required skills */}
          <div className="grid gap-2">
            <label className="linkedin-label">
              Required skills
              <select
                className="linkedin-input"
                defaultValue=""
                onChange={(e) => {
                  addSkill(e.target.value);
                  e.target.value = "";
                }}
              >
                <option value="">Select a skill to add</option>
                {JOB_SKILL_GROUPS.map((group) => (
                  <optgroup key={group.group} label={group.group}>
                    {group.skills.map((skill) => (
                      <option key={skill} value={skill}>
                        {skill}
                      </option>
                    ))}
                  </optgroup>
                ))}
              </select>
            </label>
            <div className="flex flex-wrap gap-2">
              {skills.map((skill) => (
                <button
                  className="linkedin-pill min-h-8 px-3 text-xs"
                  key={skill}
                  onClick={() => removeSkill(skill)}
                  type="button"
                >
                  {skill} ×
                </button>
              ))}
              {skills.length === 0 && (
                <p className="text-xs font-semibold text-linkedin-muted">
                  No skills added yet. Select from the dropdown or add a custom skill below.
                </p>
              )}
            </div>
            <div className="flex gap-2">
              <input
                className="linkedin-input"
                onChange={(e) => setCustomSkill(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    addSkill(customSkill);
                    setCustomSkill("");
                  }
                }}
                placeholder="Add a custom skill"
                value={customSkill}
              />
              <button
                className="linkedin-secondary min-h-12 shrink-0 px-4"
                onClick={() => {
                  addSkill(customSkill);
                  setCustomSkill("");
                }}
                type="button"
              >
                Add
              </button>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <label className="linkedin-label">
              Salary min (USD)
              <input
                className="linkedin-input"
                min="0"
                onChange={(e) => setSalaryMin(e.target.value)}
                placeholder="80000"
                type="number"
                value={salaryMin}
              />
            </label>
            <label className="linkedin-label">
              Salary max (USD)
              <input
                className="linkedin-input"
                min="0"
                onChange={(e) => setSalaryMax(e.target.value)}
                placeholder="120000"
                type="number"
                value={salaryMax}
              />
            </label>
          </div>
          <label className="linkedin-label">
            Description *
            <textarea
              className="linkedin-textarea"
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Describe the role, responsibilities, and requirements..."
              required
              rows={5}
              value={description}
            />
          </label>
          <div className="mt-2 flex justify-end gap-3">
            <button className="linkedin-ghost" onClick={onClose} type="button">
              Cancel
            </button>
            <button className="linkedin-primary" disabled={busy} type="submit">
              {busy ? "Posting..." : "Post job"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
