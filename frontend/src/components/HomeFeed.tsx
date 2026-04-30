import { useEffect, useRef, useState } from "react";
import { Briefcase, MapPin, MessageSquare, UserPlus } from "lucide-react";
import { Link } from "react-router-dom";
import { MemberAvatar } from "./MemberAvatar";
import { useAuth } from "../context/AuthContext";
import { api } from "../services/api";
import type { Job, MemberProfile, Session } from "../types/platform";
import {
  formatCurrencyRange,
  formatLocation,
  humanize,
  jobCompanyLabel,
  memberDisplayName,
} from "../utils/formatting";

export function HomeFeed() {
  const { session, logout } = useAuth();
  const profile = session?.profile ?? null;
  const logoutRef = useRef(logout);
  logoutRef.current = logout;

  useEffect(() => {
    if (!session) logoutRef.current();
  }, [session]);

  if (!session) return null;

  return (
    <div className="min-h-screen bg-[#f4f2ee] py-6">
      <div className="mx-auto flex max-w-[1128px] gap-6 px-4">

        {/* Left column — 225 px */}
        <aside className="w-[225px] shrink-0 space-y-3">
          <ProfileSummaryCard
            displayName={profile ? memberDisplayName(profile) : session.displayName}
            headline={profile?.headline ?? null}
            profile={profile}
          />
        </aside>

        {/* Middle column — flexible */}
        <main className="min-w-0 flex-1 space-y-3">
          <ShareBox
            displayName={profile ? memberDisplayName(profile) : session.displayName}
            profile={profile}
          />
          <JobRecommendations session={session} />
        </main>

        {/* Right column — 300 px */}
        <aside className="w-[300px] shrink-0 space-y-3">
          <ProfileStatsCard profile={profile} />
          <PeopleYouMayKnow session={session} />
        </aside>

      </div>
    </div>
  );
}

// ── Profile Summary Card (left) ───────────────────────────────────────────────

interface ProfileSummaryCardProps {
  displayName: string;
  headline: string | null;
  profile: MemberProfile | null;
}

function ProfileSummaryCard({ displayName, headline, profile }: ProfileSummaryCardProps) {
  return (
    <div className="overflow-hidden rounded-lg border border-[#e0e0e0] bg-white">
      <div className="h-[54px] w-full bg-[#a0b4b7]" />
      <div className="px-4 pb-4">
        <div className="-mt-7 mb-3 inline-flex rounded-full border-2 border-white">
          <MemberAvatar name={displayName} profile={profile} size="lg" />
        </div>
        <p className="text-sm font-semibold leading-snug text-linkedin-text">{displayName}</p>
        {headline ? (
          <p className="mt-0.5 line-clamp-2 text-xs text-linkedin-muted">{headline}</p>
        ) : null}
        <hr className="my-3 border-[#e0e0e0]" />
        <div className="flex items-center justify-between text-xs">
          <span className="text-linkedin-muted">Profile viewers</span>
          <span className="font-semibold text-linkedin-blue">{profile?.profile_views ?? 0}</span>
        </div>
        <div className="mt-2 flex items-center justify-between text-xs">
          <span className="text-linkedin-muted">Connections</span>
          <span className="font-semibold text-linkedin-blue">{profile?.connections_count ?? 0}</span>
        </div>
        <hr className="my-3 border-[#e0e0e0]" />
        <Link
          className="text-xs font-semibold text-linkedin-blue hover:underline"
          to="/profile"
        >
          View full profile
        </Link>
      </div>
    </div>
  );
}

// ── Share Box (middle top) ─────────────────────────────────────────────────────

function ShareBox({
  displayName,
  profile,
}: {
  displayName: string;
  profile: MemberProfile | null;
}) {
  return (
    <div className="rounded-lg border border-[#e0e0e0] bg-white p-4">
      <div className="flex items-center gap-3">
        <MemberAvatar name={displayName} profile={profile} size="md" />
        <Link
          className="flex-1 rounded-full border border-[#c3c3c3] px-4 py-2.5 text-sm font-semibold text-linkedin-muted transition-colors hover:border-linkedin-text hover:bg-neutral-50"
          to="/jobs"
        >
          Browse jobs and opportunities
        </Link>
      </div>
      <hr className="my-3 border-[#e0e0e0]" />
      <div className="flex items-center justify-around">
        <Link
          className="flex items-center gap-2 rounded px-3 py-2 text-xs font-semibold text-linkedin-muted transition-colors hover:bg-neutral-50"
          to="/jobs"
        >
          <Briefcase className="h-4 w-4 text-[#70b5f9]" />
          Find jobs
        </Link>
        <Link
          className="flex items-center gap-2 rounded px-3 py-2 text-xs font-semibold text-linkedin-muted transition-colors hover:bg-neutral-50"
          to="/network"
        >
          <UserPlus className="h-4 w-4 text-[#7fc15e]" />
          Network
        </Link>
        <Link
          className="flex items-center gap-2 rounded px-3 py-2 text-xs font-semibold text-linkedin-muted transition-colors hover:bg-neutral-50"
          to="/messages"
        >
          <MessageSquare className="h-4 w-4 text-[#e7a33e]" />
          Messaging
        </Link>
      </div>
    </div>
  );
}

// ── Job Recommendations (middle) ──────────────────────────────────────────────

function JobRecommendations({ session }: { session: Session }) {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [savedIds, setSavedIds] = useState<Set<string>>(new Set());

  const load = () => {
    setBusy(true);
    setError(null);
    const skill = session.profile?.skills?.[0] ?? "";
    api
      .searchJobs({ keyword: skill, limit: 5 })
      .then(setJobs)
      .catch((e: unknown) => {
        setError(e instanceof Error ? e.message : "Failed to load jobs.");
      })
      .finally(() => setBusy(false));
  };

  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(load, [session]);

  const saveJob = async (jobId: string) => {
    try {
      await api.saveJob(jobId, session.token);
      setSavedIds((prev) => new Set([...prev, jobId]));
    } catch {}
  };

  if (error) {
    return (
      <div className="rounded-lg border border-red-200 bg-white p-5">
        <p className="text-sm text-red-600">{error}</p>
        <button
          className="mt-2 text-xs font-semibold text-linkedin-blue hover:underline"
          onClick={load}
          type="button"
        >
          Retry
        </button>
      </div>
    );
  }

  if (busy) {
    return (
      <div className="rounded-lg border border-[#e0e0e0] bg-white p-5 text-sm text-linkedin-muted">
        Loading jobs for you...
      </div>
    );
  }
  if (jobs.length === 0) return null;

  return (
    <div className="rounded-lg border border-[#e0e0e0] bg-white">
      <div className="px-5 pb-2 pt-4">
        <p className="font-semibold text-linkedin-text">Jobs recommended for you</p>
        <p className="mt-0.5 text-xs text-linkedin-muted">Based on your profile and skills</p>
      </div>
      <div className="divide-y divide-[#e0e0e0]">
        {jobs.map((job) => (
          <article className="px-5 py-4" key={job.job_id}>
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <h3 className="text-sm font-semibold leading-snug text-linkedin-text">
                  {job.title}
                </h3>
                <p className="mt-0.5 text-xs text-linkedin-muted">{jobCompanyLabel(job)}</p>
                <div className="mt-1 flex items-center gap-1 text-xs text-linkedin-muted">
                  <MapPin className="h-3 w-3 shrink-0" />
                  {formatLocation(job.location)}
                  {job.work_mode ? ` · ${humanize(job.work_mode)}` : ""}
                </div>
                {job.salary_min || job.salary_max ? (
                  <p className="mt-1 text-xs font-semibold text-linkedin-success">
                    {formatCurrencyRange(job.salary_min, job.salary_max, job.salary_currency)}
                  </p>
                ) : null}
              </div>
            </div>
            <div className="mt-3 flex gap-2">
              <Link
                className="linkedin-secondary min-h-8 px-3 text-xs"
                to={`/jobs?job=${job.job_id}`}
              >
                View job
              </Link>
              <button
                className="linkedin-ghost min-h-8 px-3 text-xs"
                disabled={savedIds.has(job.job_id)}
                onClick={() => void saveJob(job.job_id)}
                type="button"
              >
                {savedIds.has(job.job_id) ? "Saved" : "Save"}
              </button>
            </div>
          </article>
        ))}
      </div>
      <div className="px-5 py-3 text-center">
        <Link
          className="text-sm font-semibold text-linkedin-blue hover:underline"
          to="/jobs"
        >
          Show all jobs
        </Link>
      </div>
    </div>
  );
}

// ── Profile Stats Card (right top) ───────────────────────────────────────────

function ProfileStatsCard({ profile }: { profile: MemberProfile | null }) {
  return (
    <div className="rounded-lg border border-[#e0e0e0] bg-white p-4">
      <p className="mb-3 text-sm font-semibold text-linkedin-text">Your stats</p>
      <div className="grid gap-2">
        <div className="flex items-center justify-between text-xs">
          <span className="text-linkedin-muted">Profile viewers</span>
          <span className="font-semibold text-linkedin-blue">{profile?.profile_views ?? 0}</span>
        </div>
        <div className="flex items-center justify-between text-xs">
          <span className="text-linkedin-muted">Connections</span>
          <span className="font-semibold text-linkedin-blue">{profile?.connections_count ?? 0}</span>
        </div>
      </div>
      <hr className="my-3 border-[#e0e0e0]" />
      <Link className="text-xs font-semibold text-linkedin-blue hover:underline" to="/profile">
        View full profile
      </Link>
    </div>
  );
}

// ── People You May Know (right) ───────────────────────────────────────────────

function PeopleYouMayKnow({ session }: { session: Session }) {
  const [people, setPeople] = useState<MemberProfile[]>([]);
  const [connecting, setConnecting] = useState<Record<string, boolean>>({});

  useEffect(() => {
    const skill = session.profile?.skills?.[0] ?? "";
    api
      .searchMembers({ skill, limit: 8 }, session.token)
      .then((results) => setPeople(results.filter((p) => p.member_id !== session.id)))
      .catch(() => {});
  }, [session]);

  const connect = async (memberId: string) => {
    setConnecting((prev) => ({ ...prev, [memberId]: true }));
    try {
      await api.createConnectionRequest(session.id, memberId, session.token);
    } catch {
      setConnecting((prev) => ({ ...prev, [memberId]: false }));
    }
  };

  if (people.length === 0) return null;

  return (
    <div className="rounded-lg border border-[#e0e0e0] bg-white p-4">
      <p className="mb-3 text-sm font-semibold text-linkedin-text">People you may know</p>
      <div className="grid gap-3">
        {people.slice(0, 5).map((person) => (
          <div className="flex items-center gap-3" key={person.member_id}>
            <MemberAvatar
              name={memberDisplayName(person)}
              profile={person}
              size="sm"
            />
            <div className="min-w-0 flex-1">
              <p className="truncate text-xs font-semibold leading-snug text-linkedin-text">
                {memberDisplayName(person)}
              </p>
              {person.headline ? (
                <p className="line-clamp-1 text-xs text-linkedin-muted">{person.headline}</p>
              ) : null}
            </div>
            <button
              className="linkedin-secondary min-h-7 shrink-0 px-2.5 text-xs"
              disabled={connecting[person.member_id]}
              onClick={() => void connect(person.member_id)}
              type="button"
            >
              {connecting[person.member_id] ? "Sent" : "Connect"}
            </button>
          </div>
        ))}
      </div>
      <hr className="my-3 border-[#e0e0e0]" />
      <Link className="text-xs font-semibold text-linkedin-blue hover:underline" to="/network">
        View all
      </Link>
    </div>
  );
}
