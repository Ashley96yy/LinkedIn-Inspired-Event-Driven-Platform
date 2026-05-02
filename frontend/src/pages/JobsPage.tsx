import { FormEvent, useCallback, useEffect, useState } from "react";
import { Bookmark, Loader2, Search, Send } from "lucide-react";
import { useSearchParams } from "react-router-dom";
import { EmptyState } from "../components/EmptyState";
import { Feedback } from "../components/Feedback";
import { StatusPill } from "../components/StatusPill";
import { useAuth } from "../context/AuthContext";
import { ApiError, api, createIdempotencyKey } from "../services/api";
import type { Job, MemberProfile } from "../types/platform";
import {
  formatCurrencyRange,
  formatLocation,
  formatNumber,
  humanize,
  jobCompanyLabel,
  shortId,
  truncate,
} from "../utils/formatting";

function describeError(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "Something went wrong.";
}

function cleanFilters<T extends Record<string, string | number>>(filters: T): T {
  return Object.fromEntries(
    Object.entries(filters).filter(([, value]) => value !== "" && value != null),
  ) as T;
}

export function JobsPage() {
  const { session } = useAuth();
  const [searchParams, setSearchParams] = useSearchParams();
  const [profile, setProfile] = useState<MemberProfile | null>(null);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [selectedJob, setSelectedJob] = useState<Job | null>(null);
  const [coverLetter, setCoverLetter] = useState("");
  const [filters, setFilters] = useState({
    keyword: "",
    location: "",
    employment_type: "",
    industry: "",
    work_mode: "",
    limit: 30,
    offset: 0,
  });
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [applied, setApplied] = useState(false);

  const loadJob = useCallback(
    async (jobId: string) => {
      if (!session) return;
      setBusy(true);
      setError(null);
      try {
        const job = await api.getJob(jobId, session.token);
        setSelectedJob(job);
      } catch (loadError) {
        setError(describeError(loadError));
      } finally {
        setBusy(false);
      }
    },
    [session],
  );

  const searchJobs = useCallback(
    async (event?: FormEvent) => {
      event?.preventDefault();
      setBusy(true);
      setError(null);
      try {
        const result = await api.searchJobs(cleanFilters(filters));
        setJobs(result);
        if (result[0]) {
          setSearchParams({ job: result[0].job_id });
          await loadJob(result[0].job_id);
        } else {
          setSelectedJob(null);
        }
      } catch (searchError) {
        setError(describeError(searchError));
      } finally {
        setBusy(false);
      }
    },
    [filters, loadJob, setSearchParams],
  );

  useEffect(() => {
    if (!session) return;
    void api.getMember(session.id, session.token).then(setProfile).catch(() => null);
    void searchJobs();
    // Initial load only; explicit submits use the latest filters.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [session]);

  useEffect(() => {
    const jobId = searchParams.get("job");
    if (jobId) void loadJob(jobId);
  }, [loadJob, searchParams]);

  useEffect(() => {
    setApplied(false);
    if (!session || !selectedJob) return;
    // Check if the member has already applied to this job to prevent duplicate submissions
    void api.applicationsByMember(session.id, session.token, 1, 100).then((result) => {
      const alreadyApplied = result.items.some(
        (application) => application.job_id === selectedJob.job_id
      );
      if (alreadyApplied) setApplied(true);
    }).catch(() => null);
  }, [selectedJob, session]);

  const chooseJob = (job: Job) => {
    setSearchParams({ job: job.job_id });
    setMessage(null);
    setError(null);
    void loadJob(job.job_id);
  };

  const apply = async () => {
    if (!session || !selectedJob) return;
    setBusy(true);
    setMessage(null);
    setError(null);
    try {
      await api.submitApplication({
        job_id: selectedJob.job_id,
        member_id: session.id,
        resume_ref: `member:${session.id}:resume`,
        resume_text: profile?.resume_text ?? undefined,
        cover_letter: coverLetter.trim() || undefined,
        answers: { source: "frontend" },
        idempotency_key: createIdempotencyKey("application"),
      }, session.token);
      setCoverLetter("");
      setApplied(true);
      setMessage("Application submitted successfully!");
    } catch (applyError) {
      setError(describeError(applyError));
    } finally {
      setBusy(false);
    }
  };

  const save = async () => {
    if (!session || !selectedJob) return;
    setMessage(null);
    setError(null);
    try {
      await api.saveJob(selectedJob.job_id, session.token);
      setMessage("Job saved.");
    } catch (saveError) {
      setError(describeError(saveError));
    }
  };

  return (
    <div className="grid h-[calc(100vh-120px)] grid-cols-[minmax(0,0.8fr)_minmax(360px,1.2fr)] gap-6 overflow-hidden max-lg:h-auto max-lg:grid-cols-1">
      <section className="grid content-start gap-5 overflow-y-auto pr-2">
        <form className="linkedin-card p-5" onSubmit={searchJobs}>
          <div className="mb-5 flex items-center justify-between gap-3">
            <div>
              <p className="text-xs font-bold uppercase text-linkedin-blue">Jobs</p>
              <h1 className="text-2xl font-bold text-linkedin-text">Search jobs</h1>
            </div>
            <button className="linkedin-primary" disabled={busy} type="submit">
              {busy ? <Loader2 className="h-5 w-5 animate-spin" /> : <Search className="h-5 w-5" />}
              Search
            </button>
          </div>
          <div className="grid grid-cols-5 gap-3 max-xl:grid-cols-3 max-md:grid-cols-1">
            <label className="linkedin-label">
              Keyword
              <input
                className="linkedin-input"
                onChange={(event) => {
                  const value = event.target.value;
                  setFilters((current) => ({ ...current, keyword: value }));
                }}
                placeholder="Engineer, product"
                value={filters.keyword}
              />
            </label>
            <label className="linkedin-label">
              Location
              <input
                className="linkedin-input"
                onChange={(event) => {
                  const value = event.target.value;
                  setFilters((current) => ({ ...current, location: value }));
                }}
                placeholder="San Jose"
                value={filters.location}
              />
            </label>
            <label className="linkedin-label">
              Type
              <select
                className="linkedin-input"
                onChange={(event) => {
                  const value = event.target.value;
                  setFilters((current) => ({
                    ...current,
                    employment_type: value,
                  }));
                }}
                value={filters.employment_type}
              >
                <option value="">Any</option>
                <option value="full_time">Full time</option>
                <option value="part_time">Part time</option>
                <option value="contract">Contract</option>
                <option value="internship">Internship</option>
              </select>
            </label>
            <label className="linkedin-label">
              Mode
              <select
                className="linkedin-input"
                onChange={(event) => {
                  const value = event.target.value;
                  setFilters((current) => ({ ...current, work_mode: value }));
                }}
                value={filters.work_mode}
              >
                <option value="">Any</option>
                <option value="remote">Remote</option>
                <option value="hybrid">Hybrid</option>
                <option value="onsite">Onsite</option>
              </select>
            </label>
            <label className="linkedin-label">
              Industry
              <input
                className="linkedin-input"
                onChange={(event) => {
                  const value = event.target.value;
                  setFilters((current) => ({ ...current, industry: value }));
                }}
                placeholder="Technology"
                value={filters.industry}
              />
            </label>
          </div>
        </form>

        <Feedback message={message} />
        <Feedback message={error} tone="error" />

        <section className="linkedin-card p-5">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-xl font-bold text-linkedin-text">Open roles</h2>
            <span className="text-sm font-semibold text-linkedin-muted">
              {jobs.length} results
            </span>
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
                onClick={() => chooseJob(job)}
                type="button"
              >
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <h3 className="text-lg font-bold text-linkedin-text">{job.title}</h3>
                    <p className="text-sm font-semibold text-linkedin-muted">
                      {jobCompanyLabel(job)}
                    </p>
                    <p className="text-xs font-semibold text-linkedin-muted">
                      Recruiter {shortId(job.recruiter_id)} · {formatLocation(job.location)}
                    </p>
                  </div>
                  <StatusPill status={job.status} />
                </div>
                <p className="text-sm text-linkedin-muted">
                  {truncate(job.description, 160)}
                </p>
                <div className="flex flex-wrap gap-2 text-xs font-bold text-linkedin-muted">
                  <span>{humanize(job.employment_type)}</span>
                  <span>{humanize(job.work_mode)}</span>
                  <span>{formatNumber(job.applicants_count)} applicants</span>
                </div>
              </button>
            ))}
            {jobs.length === 0 ? <EmptyState>No jobs matched the current filters.</EmptyState> : null}
          </div>
        </section>
      </section>

      <aside className="sticky top-0 self-start h-full min-h-0 overflow-hidden max-lg:static max-lg:h-auto">
        <section className="linkedin-card h-full overflow-y-auto p-5">
          <div className="mb-4 flex items-start justify-between gap-3">
            <div>
              <h2 className="text-xl font-bold text-linkedin-text">Job detail</h2>
              {selectedJob ? (
                <p className="mt-1 text-sm font-semibold text-linkedin-muted">
                  {jobCompanyLabel(selectedJob)} · Recruiter {shortId(selectedJob.recruiter_id)}
                </p>
              ) : null}
            </div>
            {selectedJob ? <StatusPill status={selectedJob.status} /> : null}
          </div>
          {selectedJob ? (
            <div className="grid gap-4">
              <div>
                <h3 className="text-2xl font-bold text-linkedin-text">
                  {selectedJob.title}
                </h3>
                <p className="mt-2 text-sm text-linkedin-muted">
                  {selectedJob.description}
                </p>
              </div>
              <div className="grid grid-cols-2 gap-3 text-sm font-semibold text-linkedin-muted">
                <span className="rounded bg-neutral-50 p-3">
                  {humanize(selectedJob.seniority_level)}
                </span>
                <span className="rounded bg-neutral-50 p-3">
                  {humanize(selectedJob.employment_type)}
                </span>
                <span className="rounded bg-neutral-50 p-3">
                  {formatCurrencyRange(
                    selectedJob.salary_min,
                    selectedJob.salary_max,
                    selectedJob.salary_currency,
                  )}
                </span>
                <span className="rounded bg-neutral-50 p-3">
                  {formatNumber(selectedJob.views_count)} views
                </span>
              </div>
              <div className="flex flex-wrap gap-2">
                {(selectedJob.skills_required ?? []).slice(0, 10).map((skill) => (
                  <span
                    className="rounded-full bg-emerald-50 px-3 py-1 text-xs font-bold text-linkedin-success"
                    key={skill}
                  >
                    {skill}
                  </span>
                ))}
              </div>
              <label className="linkedin-label">
                Cover letter
                <textarea
                  className="linkedin-textarea"
                  onChange={(event) => setCoverLetter(event.target.value)}
                  placeholder="Write a cover letter (optional)..."
                  rows={6}
                  value={coverLetter}
                />
              </label>
              <div className="flex flex-wrap gap-3">
                <button
                  className="linkedin-primary"
                  disabled={busy || applied || selectedJob.status !== "open"}
                  onClick={() => void apply()}
                  type="button"
                >
                  <Send className="h-5 w-5" />
                  {applied ? "Applied ✓" : "Apply"}
                </button>
                <button
                  className="linkedin-secondary"
                  disabled={selectedJob.status !== "open"}
                  onClick={() => void save()}
                  type="button"
                >
                  <Bookmark className="h-5 w-5" />
                  Save
                </button>
              </div>
            </div>
          ) : (
            <EmptyState>Select a role to view details.</EmptyState>
          )}
        </section>
      </aside>
    </div>
  );
}
