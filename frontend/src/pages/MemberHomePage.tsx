import { useCallback, useEffect, useMemo, useState } from "react";
import { Briefcase, MessageCircle, Search, Users } from "lucide-react";
import { Link } from "react-router-dom";
import { BarChart, MetricTile } from "../components/Charts";
import { EmptyState } from "../components/EmptyState";
import { Feedback } from "../components/Feedback";
import { MemberAvatar } from "../components/MemberAvatar";
import { StatusPill } from "../components/StatusPill";
import { useAuth } from "../context/AuthContext";
import { ApiError, api } from "../services/api";
import type {
  ApplicationRecord,
  Job,
  MemberDashboard,
  MemberProfile,
} from "../types/platform";
import {
  formatDate,
  formatLocation,
  formatNumber,
  humanize,
  jobCompanyLabel,
  memberDisplayName,
  shortId,
  truncate,
} from "../utils/formatting";

function describeError(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "Something went wrong.";
}

export function MemberHomePage() {
  const { session } = useAuth();
  const [dashboard, setDashboard] = useState<MemberDashboard | null>(null);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [applications, setApplications] = useState<ApplicationRecord[]>([]);
  const [people, setPeople] = useState<MemberProfile[]>([]);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const profile = session?.profile ?? null;

  const load = useCallback(async () => {
    if (!session) return;
    setBusy(true);
    setMessage(null);
    try {
      const [dashboardResult, jobsResult, applicationsResult, peopleResult] =
        await Promise.all([
          api.memberDashboard(session.id, session.token),
          api.searchJobs({ limit: 6, offset: 0 }),
          api.applicationsByMember(session.id),
          api.searchMembers({ limit: 8, offset: 0 }, session.token),
        ]);
      setDashboard(dashboardResult);
      setJobs(jobsResult);
      setApplications(applicationsResult.items);
      setPeople(peopleResult.filter((person) => person.member_id !== session.id));
    } catch (error) {
      setMessage(describeError(error));
    } finally {
      setBusy(false);
    }
  }, [session]);

  useEffect(() => {
    void load();
  }, [load]);

  const statusData = useMemo(
    () =>
      dashboard?.application_status_breakdown.map((item) => ({
        label: humanize(item.status),
        value: item.count,
      })) ?? [],
    [dashboard],
  );

  return (
    <div className="grid gap-6">
      <section className="grid grid-cols-[minmax(0,0.7fr)_minmax(0,1.3fr)] gap-6 max-lg:grid-cols-1">
        <aside className="linkedin-card overflow-hidden">
          <div className="h-20 bg-gradient-to-r from-linkedin-blue to-linkedin-teal" />
          <div className="px-5 pb-5">
            <div className="-mt-9 inline-flex rounded-full border-4 border-white">
              <MemberAvatar name={session?.displayName} profile={profile} size="lg" />
            </div>
            <h1 className="mt-3 text-2xl font-bold text-linkedin-text">
              {profile ? memberDisplayName(profile) : session?.displayName}
            </h1>
            <p className="mt-1 text-sm font-semibold text-linkedin-muted">
              {profile?.headline ?? "LinkedIn member"}
            </p>
            <p className="mt-2 text-sm text-linkedin-muted">
              {profile?.location ?? "United States"}
            </p>
            <div className="mt-5 grid grid-cols-2 gap-3">
              <Link className="linkedin-secondary px-4" to="/jobs">
                <Search className="h-5 w-5" />
                Jobs
              </Link>
              <Link className="linkedin-secondary px-4" to="/messages">
                <MessageCircle className="h-5 w-5" />
                Message
              </Link>
            </div>
          </div>
        </aside>

        <div className="grid gap-4">
          <div className="grid grid-cols-3 gap-4 max-md:grid-cols-1">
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
          </div>
          <Feedback message={message} tone="error" />
          {busy ? (
            <p className="linkedin-card p-5 text-sm font-semibold text-linkedin-muted">
              Loading your home feed...
            </p>
          ) : null}
          <section className="linkedin-card p-5">
            <div className="flex items-center justify-between gap-3">
              <div>
                <p className="text-xs font-bold uppercase text-linkedin-blue">
                  Recommended
                </p>
                <h2 className="text-xl font-bold text-linkedin-text">Jobs for you</h2>
              </div>
              <Link className="linkedin-secondary min-h-10 px-4" to="/jobs">
                See all
              </Link>
            </div>
            <div className="mt-5 grid gap-3">
              {jobs.slice(0, 4).map((job) => (
                <Link
                  className="rounded-lg border border-linkedin-border bg-white p-4 transition hover:border-linkedin-blue hover:bg-linkedin-blue-light"
                  key={job.job_id}
                  to={`/jobs?job=${job.job_id}`}
                >
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <h3 className="font-bold text-linkedin-text">{job.title}</h3>
                      <p className="text-sm font-semibold text-linkedin-muted">
                        {jobCompanyLabel(job)}
                      </p>
                      <p className="text-xs font-semibold text-linkedin-muted">
                        Recruiter {shortId(job.recruiter_id)} · {formatLocation(job.location)}
                      </p>
                    </div>
                    <StatusPill status={job.work_mode} />
                  </div>
                  <p className="mt-3 text-sm text-linkedin-muted">
                    {truncate(job.description, 130)}
                  </p>
                </Link>
              ))}
              {jobs.length === 0 ? <EmptyState>No roles returned yet.</EmptyState> : null}
            </div>
          </section>
        </div>
      </section>

      <section className="grid grid-cols-[minmax(0,1fr)_minmax(320px,0.6fr)] gap-6 max-lg:grid-cols-1">
        <section className="linkedin-card p-5">
          <div className="mb-5 flex items-center justify-between">
            <h2 className="text-xl font-bold text-linkedin-text">Recent applications</h2>
            <Briefcase className="h-5 w-5 text-linkedin-blue" />
          </div>
          <div className="grid gap-3">
            {applications.slice(0, 5).map((application) => (
              <div
                className="flex items-center justify-between gap-4 rounded-lg border border-linkedin-border p-4"
                key={application.application_id}
              >
                <div>
                  <p className="font-bold text-linkedin-text">
                    {shortId(application.job_id)}
                  </p>
                  <p className="text-sm font-semibold text-linkedin-muted">
                    {formatDate(application.application_datetime)}
                  </p>
                </div>
                <StatusPill status={application.status} />
              </div>
            ))}
            {applications.length === 0 ? (
              <EmptyState>No applications yet.</EmptyState>
            ) : null}
          </div>
        </section>

        <BarChart title="Application status" data={statusData} />
      </section>

      <section className="linkedin-card p-5">
        <div className="flex items-center gap-3">
          <Users className="h-6 w-6 text-linkedin-teal" />
          <h2 className="text-xl font-bold text-linkedin-text">
            People you may know
          </h2>
        </div>
        <div className="mt-4 grid grid-cols-4 gap-3 max-lg:grid-cols-2 max-sm:grid-cols-1">
          {people.map((person) => (
            <article
              className="rounded-lg border border-linkedin-border bg-white p-4"
              key={person.member_id}
            >
              <div className="flex items-center gap-3">
                <MemberAvatar profile={person} />
                <div className="min-w-0">
                  <h3 className="truncate font-bold text-linkedin-text">
                    {memberDisplayName(person)}
                  </h3>
                  <p className="truncate text-sm font-semibold text-linkedin-muted">
                    {person.headline ?? person.location ?? "LinkedIn member"}
                  </p>
                </div>
              </div>
              <Link
                className="linkedin-secondary mt-4 min-h-10 w-full px-4"
                to={`/messages?member=${person.member_id}`}
              >
                Message
              </Link>
            </article>
          ))}
          {people.length === 0 ? (
            <div className="col-span-full">
              <EmptyState>No member suggestions returned yet.</EmptyState>
            </div>
          ) : null}
        </div>
      </section>
    </div>
  );
}
