import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import { BarChart, MetricTile } from "./components/Charts";
import { api, ApiError, createIdempotencyKey } from "./services/api";
import type {
  AiTaskResult,
  AiTaskStatus,
  AiTaskSummary,
  ApplicationRecord,
  Funnel,
  Job,
  MemberDashboard,
  MemberProfile,
  RecruiterDashboard,
  Role,
  Session,
} from "./types/platform";
import {
  displayNameFromEmail,
  formatCurrencyRange,
  formatDate,
  formatLocation,
  formatNumber,
  humanize,
  shortId,
  statusTone,
  truncate,
} from "./utils/formatting";

const SESSION_KEY = "linkedin-distributed-session";
const applicationStatuses = ["reviewing", "interview", "offer", "rejected"];

function readStoredSession(): Session | null {
  try {
    const raw = localStorage.getItem(SESSION_KEY);
    return raw ? (JSON.parse(raw) as Session) : null;
  } catch {
    return null;
  }
}

function persistSession(session: Session | null) {
  if (session) {
    localStorage.setItem(SESSION_KEY, JSON.stringify(session));
  } else {
    localStorage.removeItem(SESSION_KEY);
  }
}

function describeError(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "Something went wrong.";
}

function cleanFilters<T extends Record<string, unknown>>(filters: T): T {
  return Object.fromEntries(
    Object.entries(filters).filter(([, value]) => value !== "" && value != null),
  ) as T;
}

function StatusPill({ status }: { status?: string | null }) {
  return (
    <span className={`status-pill ${statusTone(status)}`}>{humanize(status)}</span>
  );
}

function App() {
  const [session, setSessionState] = useState<Session | null>(readStoredSession);

  const setSession = (next: Session | null) => {
    persistSession(next);
    setSessionState(next);
  };

  return (
    <div className="app-shell">
      <TopBar session={session} onLogout={() => setSession(null)} />
      <main>
        {!session ? (
          <AuthGateway onSession={setSession} />
        ) : session.role === "member" ? (
          <MemberWorkspace session={session} />
        ) : (
          <RecruiterWorkspace session={session} />
        )}
      </main>
    </div>
  );
}

function TopBar({
  session,
  onLogout,
}: {
  session: Session | null;
  onLogout: () => void;
}) {
  return (
    <header className="topbar">
      <div className="brand-lockup">
        <span className="brand-mark">in</span>
        <div>
          <strong>LinkedIn Distributed System</strong>
          <span>Member and recruiter workspace</span>
        </div>
      </div>
      {session ? (
        <div className="identity-strip">
          <span>{session.displayName}</span>
          <StatusPill status={session.role} />
          <button className="ghost-button" type="button" onClick={onLogout}>
            Sign out
          </button>
        </div>
      ) : null}
    </header>
  );
}

function AuthGateway({ onSession }: { onSession: (session: Session) => void }) {
  const [mode, setMode] = useState<Role>("member");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [isCreating, setIsCreating] = useState(false);
  const [firstName, setFirstName] = useState("");
  const [lastName, setLastName] = useState("");
  const [headline, setHeadline] = useState("");
  const [skills, setSkills] = useState("");
  const [resumeText, setResumeText] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setMessage(null);
    try {
      if (mode === "member" && isCreating) {
        await api.createMember({
          first_name: firstName.trim(),
          last_name: lastName.trim(),
          email: email.trim(),
          password,
          headline: headline.trim() || undefined,
          skills: skills
            .split(",")
            .map((item) => item.trim())
            .filter(Boolean),
          resume_text: resumeText.trim() || undefined,
        });
      }

      if (mode === "member") {
        const login = await api.memberLogin(email.trim(), password);
        const profile = await api.getMember(login.member_id, login.access_token);
        onSession({
          role: "member",
          id: login.member_id,
          token: login.access_token,
          email: profile.email,
          displayName: `${profile.first_name} ${profile.last_name}`,
        });
      } else {
        const login = await api.recruiterLogin(email.trim(), password);
        onSession({
          role: "recruiter",
          id: login.recruiter_id,
          token: login.access_token,
          email: email.trim(),
          displayName: displayNameFromEmail(email.trim()),
        });
      }
    } catch (error) {
      setMessage(describeError(error));
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="auth-layout">
      <div className="auth-copy">
        <p className="eyebrow">Live project data</p>
        <h1>Professional hiring work, ready for the demo flow.</h1>
        <p>
          Search roles, track applications, review applicants, and approve
          AI-assisted shortlists.
        </p>
      </div>

      <form className="auth-panel" onSubmit={submit}>
        <div className="segmented-control" aria-label="Account type">
          <button
            className={mode === "member" ? "selected" : ""}
            type="button"
            onClick={() => setMode("member")}
          >
            Member
          </button>
          <button
            className={mode === "recruiter" ? "selected" : ""}
            type="button"
            onClick={() => setMode("recruiter")}
          >
            Recruiter
          </button>
        </div>

        {mode === "member" ? (
          <label className="inline-check">
            <input
              checked={isCreating}
              onChange={(event) => setIsCreating(event.currentTarget.checked)}
              type="checkbox"
            />
            Create member before login
          </label>
        ) : null}

        {mode === "member" && isCreating ? (
          <div className="two-column-form">
            <label>
              First name
              <input
                onChange={(event) => setFirstName(event.currentTarget.value)}
                required
                value={firstName}
              />
            </label>
            <label>
              Last name
              <input
                onChange={(event) => setLastName(event.currentTarget.value)}
                required
                value={lastName}
              />
            </label>
            <label className="span-two">
              Headline
              <input
                onChange={(event) => setHeadline(event.currentTarget.value)}
                placeholder="Software Engineer"
                value={headline}
              />
            </label>
            <label className="span-two">
              Skills
              <input
                onChange={(event) => setSkills(event.currentTarget.value)}
                placeholder="React, Kafka, Python"
                value={skills}
              />
            </label>
            <label className="span-two">
              Resume text
              <textarea
                onChange={(event) => setResumeText(event.currentTarget.value)}
                rows={4}
                value={resumeText}
              />
            </label>
          </div>
        ) : null}

        <label>
          Email
          <input
            autoComplete="email"
            onChange={(event) => setEmail(event.currentTarget.value)}
            required
            type="email"
            value={email}
          />
        </label>
        <label>
          Password
          <input
            autoComplete="current-password"
            minLength={6}
            onChange={(event) => setPassword(event.currentTarget.value)}
            required
            type="password"
            value={password}
          />
        </label>

        {message ? <p className="error-banner">{message}</p> : null}

        <button className="primary-button" disabled={busy} type="submit">
          {busy ? "Working..." : mode === "member" && isCreating ? "Create and enter" : "Enter workspace"}
        </button>
      </form>
    </section>
  );
}

function MemberWorkspace({ session }: { session: Session }) {
  const [profile, setProfile] = useState<MemberProfile | null>(null);
  const [dashboard, setDashboard] = useState<MemberDashboard | null>(null);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [selectedJob, setSelectedJob] = useState<Job | null>(null);
  const [applications, setApplications] = useState<ApplicationRecord[]>([]);
  const [jobTitles, setJobTitles] = useState<Record<string, string>>({});
  const [coverLetter, setCoverLetter] = useState("");
  const [filters, setFilters] = useState({
    keyword: "",
    location: "",
    employment_type: "",
    industry: "",
    work_mode: "",
  });
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  const loadApplications = useCallback(async () => {
    const response = await api.applicationsByMember(session.id);
    setApplications(response.items);

    const missingJobIds = Array.from(
      new Set(
        response.items
          .map((item) => item.job_id)
          .filter((jobId) => !jobTitles[jobId]),
      ),
    ).slice(0, 20);

    if (missingJobIds.length > 0) {
      const loaded = await Promise.allSettled(
        missingJobIds.map((jobId) => api.getJob(jobId)),
      );
      const next: Record<string, string> = {};
      loaded.forEach((result) => {
        if (result.status === "fulfilled") {
          next[result.value.job_id] = result.value.title;
        }
      });
      setJobTitles((current) => ({ ...current, ...next }));
    }
  }, [jobTitles, session.id]);

  const loadMemberHome = useCallback(async () => {
    setBusy(true);
    setMessage(null);
    try {
      const [profileResult, dashboardResult, jobsResult] = await Promise.all([
        api.getMember(session.id, session.token),
        api.memberDashboard(session.id, session.token),
        api.searchJobs({ limit: 20, offset: 0 }),
      ]);
      setProfile(profileResult);
      setDashboard(dashboardResult);
      setJobs(jobsResult);
      await loadApplications();
    } catch (error) {
      setMessage(describeError(error));
    } finally {
      setBusy(false);
    }
  }, [loadApplications, session.id, session.token]);

  useEffect(() => {
    void loadMemberHome();
  }, [loadMemberHome]);

  const searchJobs = async (event?: FormEvent) => {
    event?.preventDefault();
    setBusy(true);
    setMessage(null);
    try {
      const result = await api.searchJobs({
        ...cleanFilters(filters),
        limit: 30,
        offset: 0,
      });
      setJobs(result);
    } catch (error) {
      setMessage(describeError(error));
    } finally {
      setBusy(false);
    }
  };

  const openJob = async (jobId: string) => {
    setBusy(true);
    setMessage(null);
    try {
      const job = await api.getJob(jobId, session.token);
      setSelectedJob(job);
    } catch (error) {
      setMessage(describeError(error));
    } finally {
      setBusy(false);
    }
  };

  const saveSelectedJob = async () => {
    if (!selectedJob) return;
    setMessage(null);
    try {
      await api.saveJob(selectedJob.job_id, session.token);
      setMessage("Job saved successfully.");
    } catch (error) {
      setMessage(describeError(error));
    }
  };

  const applyToSelectedJob = async () => {
    if (!selectedJob) return;
    setBusy(true);
    setMessage(null);
    try {
      const response = await api.submitApplication({
        job_id: selectedJob.job_id,
        member_id: session.id,
        resume_ref: `member:${session.id}:resume`,
        resume_text: profile?.resume_text ?? undefined,
        cover_letter: coverLetter.trim() || undefined,
        answers: { source: "frontend" },
        idempotency_key: createIdempotencyKey("application"),
      });
      setCoverLetter("");
      setMessage(`Application ${shortId(response.application_id)} submitted.`);
      await Promise.all([
        loadApplications(),
        api.memberDashboard(session.id, session.token).then(setDashboard),
      ]);
    } catch (error) {
      setMessage(describeError(error));
    } finally {
      setBusy(false);
    }
  };

  const statusData =
    dashboard?.application_status_breakdown.map((item) => ({
      label: humanize(item.status),
      value: item.count,
    })) ?? [];

  return (
    <div className="workspace">
      <section className="summary-strip">
        <MetricTile
          label="Profile views"
          subtext="Last 30 days"
          value={formatNumber(dashboard?.profile_views_last_30_days)}
        />
        <MetricTile label="Applications" value={formatNumber(applications.length)} />
        <MetricTile
          label="Connections"
          value={formatNumber(profile?.connections_count)}
        />
      </section>

      {message ? <p className="notice-banner">{message}</p> : null}

      <section className="member-grid">
        <div className="left-stack">
          <form className="tool-panel" onSubmit={searchJobs}>
            <div className="section-title">
              <p className="eyebrow">Member flow</p>
              <h2>Search jobs</h2>
            </div>
            <div className="filter-grid">
              <label>
                Keyword
                <input
                  onChange={(event) =>
                    setFilters((current) => ({
                      ...current,
                      keyword: event.currentTarget.value,
                    }))
                  }
                  placeholder="Engineer, data, product"
                  value={filters.keyword}
                />
              </label>
              <label>
                Location
                <input
                  onChange={(event) =>
                    setFilters((current) => ({
                      ...current,
                      location: event.currentTarget.value,
                    }))
                  }
                  placeholder="San Jose"
                  value={filters.location}
                />
              </label>
              <label>
                Type
                <select
                  onChange={(event) =>
                    setFilters((current) => ({
                      ...current,
                      employment_type: event.currentTarget.value,
                    }))
                  }
                  value={filters.employment_type}
                >
                  <option value="">Any</option>
                  <option value="full_time">Full time</option>
                  <option value="part_time">Part time</option>
                  <option value="contract">Contract</option>
                  <option value="internship">Internship</option>
                </select>
              </label>
              <label>
                Mode
                <select
                  onChange={(event) =>
                    setFilters((current) => ({
                      ...current,
                      work_mode: event.currentTarget.value,
                    }))
                  }
                  value={filters.work_mode}
                >
                  <option value="">Any</option>
                  <option value="remote">Remote</option>
                  <option value="hybrid">Hybrid</option>
                  <option value="onsite">Onsite</option>
                </select>
              </label>
              <label>
                Industry
                <input
                  onChange={(event) =>
                    setFilters((current) => ({
                      ...current,
                      industry: event.currentTarget.value,
                    }))
                  }
                  placeholder="Technology"
                  value={filters.industry}
                />
              </label>
            </div>
            <button className="primary-button" disabled={busy} type="submit">
              Search
            </button>
          </form>

          <section className="data-panel">
            <div className="section-title">
              <h2>Open roles</h2>
              <span>{jobs.length} results</span>
            </div>
            <div className="job-list">
              {jobs.map((job) => (
                <article
                  className={`list-card ${
                    selectedJob?.job_id === job.job_id ? "selected" : ""
                  }`}
                  key={job.job_id}
                >
                  <div>
                    <h3>{job.title}</h3>
                    <p>{formatLocation(job.location)}</p>
                  </div>
                  <div className="card-meta">
                    <StatusPill status={job.work_mode} />
                    <span>{humanize(job.employment_type)}</span>
                    <span>{formatNumber(job.applicants_count)} applicants</span>
                  </div>
                  <p>{truncate(job.description, 150)}</p>
                  <button
                    className="secondary-button"
                    onClick={() => void openJob(job.job_id)}
                    type="button"
                  >
                    View detail
                  </button>
                </article>
              ))}
              {jobs.length === 0 ? (
                <p className="empty-state">No jobs matched the current filters.</p>
              ) : null}
            </div>
          </section>
        </div>

        <aside className="right-stack">
          <section className="data-panel">
            <div className="section-title">
              <h2>Job detail</h2>
              {selectedJob ? <StatusPill status={selectedJob.status} /> : null}
            </div>
            {selectedJob ? (
              <div className="detail-stack">
                <h3>{selectedJob.title}</h3>
                <p>{formatLocation(selectedJob.location)}</p>
                <p>{selectedJob.description}</p>
                <div className="detail-grid">
                  <span>{humanize(selectedJob.seniority_level)}</span>
                  <span>{humanize(selectedJob.employment_type)}</span>
                  <span>{formatCurrencyRange(selectedJob.salary_min, selectedJob.salary_max, selectedJob.salary_currency)}</span>
                  <span>{formatNumber(selectedJob.views_count)} views</span>
                </div>
                <div className="skill-row">
                  {(selectedJob.skills_required ?? []).slice(0, 10).map((skill) => (
                    <span key={skill}>{skill}</span>
                  ))}
                </div>
                <label>
                  Cover letter
                  <textarea
                    onChange={(event) => setCoverLetter(event.currentTarget.value)}
                    rows={5}
                    value={coverLetter}
                  />
                </label>
                <div className="button-row">
                  <button
                    className="primary-button"
                    disabled={busy || selectedJob.status !== "open"}
                    onClick={() => void applyToSelectedJob()}
                    type="button"
                  >
                    Apply
                  </button>
                  <button
                    className="secondary-button"
                    disabled={selectedJob.status !== "open"}
                    onClick={() => void saveSelectedJob()}
                    type="button"
                  >
                    Save job
                  </button>
                </div>
              </div>
            ) : (
              <p className="empty-state">Select a role to view details.</p>
            )}
          </section>

          <BarChart title="Application status" data={statusData} />

          <section className="data-panel">
            <div className="section-title">
              <h2>My applications</h2>
              <span>{applications.length} shown</span>
            </div>
            <div className="compact-list">
              {applications.map((application) => (
                <div className="compact-row" key={application.application_id}>
                  <div>
                    <strong>{jobTitles[application.job_id] ?? shortId(application.job_id)}</strong>
                    <span>{formatDate(application.application_datetime)}</span>
                  </div>
                  <StatusPill status={application.status} />
                </div>
              ))}
              {applications.length === 0 ? (
                <p className="empty-state">No applications yet.</p>
              ) : null}
            </div>
          </section>
        </aside>
      </section>
    </div>
  );
}

function RecruiterWorkspace({ session }: { session: Session }) {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [selectedJob, setSelectedJob] = useState<Job | null>(null);
  const [applications, setApplications] = useState<ApplicationRecord[]>([]);
  const [members, setMembers] = useState<Record<string, MemberProfile>>({});
  const [dashboard, setDashboard] = useState<RecruiterDashboard | null>(null);
  const [funnel, setFunnel] = useState<Funnel | null>(null);
  const [aiTask, setAiTask] = useState<AiTaskSummary | null>(null);
  const [aiStatus, setAiStatus] = useState<AiTaskStatus | null>(null);
  const [aiResult, setAiResult] = useState<AiTaskResult | null>(null);
  const [editedOutreach, setEditedOutreach] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  const loadAnalytics = useCallback(async () => {
    const result = await api.recruiterDashboard(session.id, session.token);
    setDashboard(result);
  }, [session.id, session.token]);

  const loadApplicationsForJob = useCallback(
    async (jobId: string) => {
      const [applicationResult, funnelResult] = await Promise.all([
        api.applicationsByJob(jobId),
        api.funnel(jobId, session.token),
      ]);
      setApplications(applicationResult.items);
      setFunnel(funnelResult);

      const missingMemberIds = Array.from(
        new Set(
          applicationResult.items
            .map((application) => application.member_id)
            .filter((memberId) => !members[memberId]),
        ),
      ).slice(0, 30);

      if (missingMemberIds.length > 0) {
        const loaded = await Promise.allSettled(
          missingMemberIds.map((memberId) => api.getMember(memberId, session.token)),
        );
        const next: Record<string, MemberProfile> = {};
        loaded.forEach((result) => {
          if (result.status === "fulfilled") {
            next[result.value.member_id] = result.value;
          }
        });
        setMembers((current) => ({ ...current, ...next }));
      }
    },
    [members, session.token],
  );

  const loadRecruiterHome = useCallback(async () => {
    setBusy(true);
    setMessage(null);
    try {
      const [jobsResult, analyticsResult] = await Promise.all([
        api.jobsByRecruiter(session.id, session.token),
        api.recruiterDashboard(session.id, session.token),
      ]);
      setJobs(jobsResult);
      setDashboard(analyticsResult);
      const first = jobsResult[0] ?? null;
      setSelectedJob(first);
      if (first) await loadApplicationsForJob(first.job_id);
    } catch (error) {
      setMessage(describeError(error));
    } finally {
      setBusy(false);
    }
  }, [loadApplicationsForJob, session.id, session.token]);

  useEffect(() => {
    void loadRecruiterHome();
  }, [loadRecruiterHome]);

  useEffect(() => {
    if (!aiTask) return undefined;
    const terminal = new Set(["completed", "rejected", "failed"]);
    const refresh = async () => {
      try {
        const status = await api.aiStatus(aiTask.task_id);
        setAiStatus(status);
        if (status.status === "awaiting_approval" || terminal.has(status.status)) {
          const result = await api.aiResult(aiTask.task_id);
          setAiResult(result);
          setEditedOutreach(result.outreach_draft ?? "");
        }
      } catch (error) {
        setMessage(describeError(error));
      }
    };
    void refresh();
    if (aiStatus && terminal.has(aiStatus.status)) return undefined;
    const timer = window.setInterval(refresh, 4000);
    return () => window.clearInterval(timer);
  }, [aiStatus, aiTask]);

  const chooseJob = async (job: Job) => {
    setSelectedJob(job);
    setMessage(null);
    setBusy(true);
    try {
      await loadApplicationsForJob(job.job_id);
    } catch (error) {
      setMessage(describeError(error));
    } finally {
      setBusy(false);
    }
  };

  const updateStatus = async (applicationId: string, status: string) => {
    if (!selectedJob) return;
    setMessage(null);
    setBusy(true);
    try {
      await api.updateApplicationStatus(
        applicationId,
        status,
        session.id,
        `Updated from recruiter workspace to ${status}`,
      );
      await Promise.all([
        loadApplicationsForJob(selectedJob.job_id),
        loadAnalytics(),
      ]);
      setMessage("Application status updated.");
    } catch (error) {
      setMessage(describeError(error));
    } finally {
      setBusy(false);
    }
  };

  const triggerAi = async () => {
    if (!selectedJob) return;
    setBusy(true);
    setMessage(null);
    setAiTask(null);
    setAiStatus(null);
    setAiResult(null);
    try {
      const task = await api.submitAiTask(selectedJob.job_id, session.id);
      setAiTask(task);
      setMessage(`AI shortlist task ${shortId(task.task_id)} queued.`);
    } catch (error) {
      setMessage(describeError(error));
    } finally {
      setBusy(false);
    }
  };

  const approveAi = async (decision: "approved" | "rejected") => {
    if (!aiTask) return;
    setBusy(true);
    setMessage(null);
    try {
      await api.approveAiTask(
        aiTask.task_id,
        session.id,
        decision,
        editedOutreach.trim() || undefined,
      );
      const [status, result] = await Promise.all([
        api.aiStatus(aiTask.task_id),
        api.aiResult(aiTask.task_id),
      ]);
      setAiStatus(status);
      setAiResult(result);
      setMessage(`AI output ${decision}.`);
    } catch (error) {
      setMessage(describeError(error));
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
      saves:
        dashboard?.saves_per_day.map((day) => ({
          label: day.date,
          value: day.saves,
        })) ?? [],
    }),
    [dashboard],
  );

  return (
    <div className="workspace">
      <section className="summary-strip">
        <MetricTile label="Posted jobs" value={formatNumber(jobs.length)} />
        <MetricTile
          label="Applicants"
          value={formatNumber(selectedJob?.applicants_count)}
          subtext={selectedJob?.title ?? "Select a job"}
        />
        <MetricTile
          label="Funnel"
          value={`${funnel?.view_to_apply_pct ?? 0}%`}
          subtext="View to apply"
        />
      </section>

      {message ? <p className="notice-banner">{message}</p> : null}

      <section className="recruiter-grid">
        <div className="left-stack">
          <section className="data-panel">
            <div className="section-title">
              <p className="eyebrow">Recruiter flow</p>
              <h2>My posted jobs</h2>
              <span>{jobs.length} jobs</span>
            </div>
            <div className="job-list">
              {jobs.map((job) => (
                <article
                  className={`list-card ${
                    selectedJob?.job_id === job.job_id ? "selected" : ""
                  }`}
                  key={job.job_id}
                >
                  <div>
                    <h3>{job.title}</h3>
                    <p>{formatLocation(job.location)}</p>
                  </div>
                  <div className="card-meta">
                    <StatusPill status={job.status} />
                    <span>{formatNumber(job.applicants_count)} applicants</span>
                    <span>{formatNumber(job.views_count)} views</span>
                  </div>
                  <button
                    className="secondary-button"
                    onClick={() => void chooseJob(job)}
                    type="button"
                  >
                    View applicants
                  </button>
                </article>
              ))}
              {jobs.length === 0 ? (
                <p className="empty-state">No jobs returned for this recruiter.</p>
              ) : null}
            </div>
          </section>

          <section className="data-panel">
            <div className="section-title">
              <h2>Applicants</h2>
              {selectedJob ? <span>{selectedJob.title}</span> : null}
            </div>
            <div className="applicant-table">
              {applications.map((application) => {
                const member = members[application.member_id];
                return (
                  <article className="applicant-row" key={application.application_id}>
                    <div>
                      <strong>
                        {member
                          ? `${member.first_name} ${member.last_name}`
                          : shortId(application.member_id)}
                      </strong>
                      <span>{member?.headline ?? shortId(application.application_id)}</span>
                      <div className="skill-row">
                        {(member?.skills ?? []).slice(0, 5).map((skill) => (
                          <span key={skill}>{skill}</span>
                        ))}
                      </div>
                    </div>
                    <StatusPill status={application.status} />
                    <div className="status-actions">
                      {applicationStatuses.map((status) => (
                        <button
                          className="mini-button"
                          disabled={busy || application.status === status}
                          key={status}
                          onClick={() => void updateStatus(application.application_id, status)}
                          type="button"
                        >
                          {humanize(status)}
                        </button>
                      ))}
                    </div>
                  </article>
                );
              })}
              {applications.length === 0 ? (
                <p className="empty-state">No applications for this job yet.</p>
              ) : null}
            </div>
          </section>
        </div>

        <aside className="right-stack">
          <section className="data-panel">
            <div className="section-title">
              <h2>AI shortlist</h2>
              {aiStatus ? <StatusPill status={aiStatus.status} /> : null}
            </div>
            <div className="detail-stack">
              <button
                className="primary-button"
                disabled={busy || !selectedJob}
                onClick={() => void triggerAi()}
                type="button"
              >
                Trigger AI shortlist
              </button>
              {aiTask ? (
                <div className="trace-box">
                  <span>Task {shortId(aiTask.task_id)}</span>
                  <span>Trace {shortId(aiTask.trace_id)}</span>
                  <span>{humanize(aiStatus?.current_step ?? aiTask.status)}</span>
                </div>
              ) : null}
              {aiResult ? (
                <>
                  <div className="compact-list">
                    {aiResult.shortlist.slice(0, 6).map((candidate, index) => (
                      <div className="compact-row" key={`${candidate.member_id}-${index}`}>
                        <div>
                          <strong>
                            {String(candidate.member_id ?? `Candidate ${index + 1}`)}
                          </strong>
                          <span>
                            Score {String(candidate.match_score ?? "n/a")}
                          </span>
                        </div>
                      </div>
                    ))}
                    {aiResult.shortlist.length === 0 ? (
                      <p className="empty-state">No AI shortlist returned yet.</p>
                    ) : null}
                  </div>
                  <label>
                    Outreach draft
                    <textarea
                      onChange={(event) => setEditedOutreach(event.currentTarget.value)}
                      rows={7}
                      value={editedOutreach}
                    />
                  </label>
                  <div className="button-row">
                    <button
                      className="primary-button"
                      disabled={busy || aiStatus?.status !== "awaiting_approval"}
                      onClick={() => void approveAi("approved")}
                      type="button"
                    >
                      Approve
                    </button>
                    <button
                      className="secondary-button"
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

          <section className="data-panel">
            <div className="section-title">
              <h2>Selected job funnel</h2>
              {funnel ? <span>{funnel.window_days} days</span> : null}
            </div>
            {funnel ? (
              <div className="funnel-grid">
                <MetricTile label="Views" value={formatNumber(funnel.views)} />
                <MetricTile label="Saves" value={formatNumber(funnel.saves)} />
                <MetricTile
                  label="Applications"
                  value={formatNumber(funnel.applications)}
                />
              </div>
            ) : (
              <p className="empty-state">Select a job to load funnel data.</p>
            )}
          </section>
        </aside>
      </section>

      <section className="analytics-grid">
        <BarChart title="Top jobs by applications" data={analyticsCharts.topApplications} />
        <BarChart title="Low traction jobs" data={analyticsCharts.lowTraction} />
        <BarChart title="City-wise applications" data={analyticsCharts.city} />
        <BarChart title="Clicks per job" data={analyticsCharts.clicks} />
        <BarChart title="Saved jobs per day" data={analyticsCharts.saves} />
      </section>
    </div>
  );
}

export default App;
