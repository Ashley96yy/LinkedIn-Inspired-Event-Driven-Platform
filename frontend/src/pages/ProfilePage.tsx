import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Edit2, MapPin } from "lucide-react";
import { EmptyState } from "../components/EmptyState";
import { PieChart } from "../components/Charts";
import { Feedback } from "../components/Feedback";
import { MemberAvatar } from "../components/MemberAvatar";
import { useAuth } from "../context/AuthContext";
import { ApiError, api } from "../services/api";
import type { MemberDashboard, MemberProfile } from "../types/platform";
import { formatDate, formatLocation, humanize, memberDisplayName } from "../utils/formatting";

function describeError(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "Something went wrong.";
}

export function ProfilePage() {
  const { session, refreshMemberProfile } = useAuth();
  const [dashboard, setDashboard] = useState<MemberDashboard | null>(null);
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const profile = session?.profile ?? null;
  const displayName = profile ? memberDisplayName(profile) : (session?.displayName ?? "");

  const load = useCallback(async () => {
    if (!session || session.role !== "member") return;
    try {
      const dash = await api.memberDashboard(session.id, session.token);
      setDashboard(dash);
    } catch {}
  }, [session]);

  useEffect(() => {
    void load();
  }, [load]);

  const saveProfile = async (updates: Parameters<typeof api.updateMember>[1]) => {
    if (!session) return;
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      await api.updateMember(session.id, updates, session.token);
      await refreshMemberProfile();
      setEditing(false);
      setMessage("Profile updated.");
    } catch (err) {
      setError(describeError(err));
    } finally {
      setBusy(false);
    }
  };

  if (!session) return null;

  return (
    <div className="mx-auto grid max-w-2xl gap-5">
      <Feedback message={message} />
      <Feedback message={error} tone="error" />

      {/* Profile header */}
      <section className="linkedin-card overflow-hidden">
        <div className="h-[120px] bg-[#a0b4b7]" />
        <div className="px-6 pb-6">
          <div className="-mt-10 mb-4 flex items-end justify-between">
            <div className="rounded-full border-4 border-white">
              <MemberAvatar name={displayName} profile={profile} size="lg" />
            </div>
            <button
              className="linkedin-secondary min-h-9 px-4 text-sm"
              onClick={() => setEditing(true)}
              type="button"
            >
              <Edit2 className="h-4 w-4" />
              Edit profile
            </button>
          </div>
          <h1 className="text-2xl font-bold text-linkedin-text">{displayName}</h1>
          {profile?.headline ? (
            <p className="mt-1 text-sm font-semibold text-linkedin-muted">{profile.headline}</p>
          ) : null}
          {profile?.location ? (
            <p className="mt-1 flex items-center gap-1 text-xs text-linkedin-muted">
              <MapPin className="h-3.5 w-3.5" />
              {formatLocation(profile.location)}
            </p>
          ) : null}
          <p className="mt-1 text-xs text-linkedin-muted">{profile?.email ?? session.email}</p>
          <div className="mt-3 flex gap-5 text-sm">
            <span>
              <strong className="text-linkedin-text">{profile?.connections_count ?? 0}</strong>{" "}
              <span className="font-semibold text-linkedin-muted">connections</span>
            </span>
            <span>
              <strong className="text-linkedin-text">{profile?.profile_views ?? 0}</strong>{" "}
              <span className="font-semibold text-linkedin-muted">profile views</span>
            </span>
          </div>
        </div>
      </section>

      {/* About */}
      {profile?.about ? (
        <section className="linkedin-card p-6">
          <h2 className="mb-3 text-lg font-bold text-linkedin-text">About</h2>
          <p className="whitespace-pre-line text-sm text-linkedin-muted">{profile.about}</p>
        </section>
      ) : null}

      {/* Skills */}
      {(profile?.skills ?? []).length > 0 ? (
        <section className="linkedin-card p-6">
          <h2 className="mb-3 text-lg font-bold text-linkedin-text">Skills</h2>
          <div className="flex flex-wrap gap-2">
            {(profile?.skills ?? []).map((skill) => (
              <span
                className="rounded-full border border-linkedin-border px-3 py-1 text-xs font-semibold text-linkedin-muted"
                key={skill}
              >
                {skill}
              </span>
            ))}
          </div>
        </section>
      ) : null}

      {/* Experience */}
      {(profile?.experience ?? []).length > 0 ? (
        <section className="linkedin-card p-6">
          <h2 className="mb-3 text-lg font-bold text-linkedin-text">Experience</h2>
          <div className="grid gap-4">
            {(profile?.experience ?? []).map((exp, i) => (
              <div className="text-sm" key={i}>
                <p className="font-semibold text-linkedin-text">{String(exp.title ?? "")}</p>
                <p className="text-linkedin-muted">{String(exp.company ?? "")}</p>
                {exp.start_date ? (
                  <p className="mt-0.5 text-xs text-linkedin-muted">
                    {formatDate(String(exp.start_date))} —{" "}
                    {exp.end_date ? formatDate(String(exp.end_date)) : "Present"}
                  </p>
                ) : null}
                {exp.description ? (
                  <p className="mt-1 text-linkedin-muted">{String(exp.description)}</p>
                ) : null}
              </div>
            ))}
          </div>
        </section>
      ) : null}

      {/* Education */}
      {(profile?.education ?? []).length > 0 ? (
        <section className="linkedin-card p-6">
          <h2 className="mb-3 text-lg font-bold text-linkedin-text">Education</h2>
          <div className="grid gap-4">
            {(profile?.education ?? []).map((edu, i) => (
              <div className="text-sm" key={i}>
                <p className="font-semibold text-linkedin-text">{String(edu.school ?? "")}</p>
                <p className="text-linkedin-muted">
                  {[edu.degree, edu.field_of_study]
                    .filter(Boolean)
                    .map(String)
                    .join(", ")}
                </p>
                {edu.start_year ? (
                  <p className="mt-0.5 text-xs text-linkedin-muted">
                    {String(edu.start_year)} —{" "}
                    {edu.end_year ? String(edu.end_year) : "Present"}
                  </p>
                ) : null}
              </div>
            ))}
          </div>
        </section>
      ) : null}

      {/* Application status chart */}
      {dashboard ? (
        <PieChart
          data={dashboard.application_status_breakdown.map((item) => ({
            label: humanize(item.status),
            value: item.count,
          }))}
          emptyLabel="No applications yet."
          title="Application activity"
        />
      ) : null}

      {editing ? (
        <EditProfileModal
          busy={busy}
          profile={profile}
          onClose={() => setEditing(false)}
          onSave={saveProfile}
        />
      ) : null}
    </div>
  );
}

// ── Edit Profile Modal ────────────────────────────────────────────────────────

interface EditProfileModalProps {
  profile: MemberProfile | null;
  busy: boolean;
  onSave: (updates: Parameters<typeof api.updateMember>[1]) => void;
  onClose: () => void;
}

function locationDisplayValue(location: string | null | undefined): string {
  if (!location) return "";
  try {
    const parsed = JSON.parse(location) as Record<string, string>;
    return [parsed.city, parsed.state, parsed.country].filter(Boolean).join(", ");
  } catch {
    return location;
  }
}

function EditProfileModal({ profile, busy, onSave, onClose }: EditProfileModalProps) {
  const [firstName, setFirstName] = useState(profile?.first_name ?? "");
  const [lastName, setLastName] = useState(profile?.last_name ?? "");
  const [headline, setHeadline] = useState(profile?.headline ?? "");
  const [about, setAbout] = useState(profile?.about ?? "");
  const [location, setLocation] = useState(locationDisplayValue(profile?.location));
  const [skillsInput, setSkillsInput] = useState((profile?.skills ?? []).join(", "));

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    const skills = skillsInput
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    onSave({
      first_name: firstName.trim() || undefined,
      last_name: lastName.trim() || undefined,
      headline: headline.trim() || undefined,
      about: about.trim() || undefined,
      location: location.trim() || undefined,
      skills,
    });
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
      onClick={onClose}
    >
      <div
        className="linkedin-card max-h-[90vh] w-full max-w-lg overflow-y-auto p-6"
        onClick={(e) => e.stopPropagation()}
      >
        <h2 className="mb-5 text-xl font-bold text-linkedin-text">Edit profile</h2>
        <form className="grid gap-4" onSubmit={handleSubmit}>
          <div className="grid grid-cols-2 gap-4">
            <label className="linkedin-label">
              First name
              <input
                className="linkedin-input"
                onChange={(e) => setFirstName(e.target.value)}
                required
                value={firstName}
              />
            </label>
            <label className="linkedin-label">
              Last name
              <input
                className="linkedin-input"
                onChange={(e) => setLastName(e.target.value)}
                required
                value={lastName}
              />
            </label>
          </div>
          <label className="linkedin-label">
            Headline
            <input
              className="linkedin-input"
              onChange={(e) => setHeadline(e.target.value)}
              placeholder="e.g. Software Engineer at..."
              value={headline}
            />
          </label>
          <label className="linkedin-label">
            About
            <textarea
              className="linkedin-textarea"
              onChange={(e) => setAbout(e.target.value)}
              placeholder="Tell your professional story..."
              rows={4}
              value={about}
            />
          </label>
          <label className="linkedin-label">
            Location
            <input
              className="linkedin-input"
              onChange={(e) => setLocation(e.target.value)}
              placeholder="e.g. San Francisco, CA"
              value={location}
            />
          </label>
          <label className="linkedin-label">
            Skills (comma-separated)
            <input
              className="linkedin-input"
              onChange={(e) => setSkillsInput(e.target.value)}
              placeholder="React, Python, SQL..."
              value={skillsInput}
            />
          </label>
          <div className="mt-2 flex justify-end gap-3">
            <button className="linkedin-ghost" onClick={onClose} type="button">
              Cancel
            </button>
            <button className="linkedin-primary" disabled={busy} type="submit">
              {busy ? "Saving..." : "Save changes"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
