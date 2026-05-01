import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { Edit2, MapPin, Trash2 } from "lucide-react";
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
  const { session, refreshMemberProfile, logout } = useAuth();
  const navigate = useNavigate();
  const [dashboard, setDashboard] = useState<MemberDashboard | null>(null);
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const deleteAccount = async () => {
    if (!session) return;
    const confirmed = window.confirm(
      "Are you sure you want to permanently delete your account? This cannot be undone.",
    );
    if (!confirmed) return;
    setBusy(true);
    setError(null);
    try {
      await api.deleteMember(session.id, session.token);
      logout();
      navigate("/login");
    } catch (err) {
      setError(describeError(err));
      setBusy(false);
    }
  };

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
            <div className="flex items-center gap-2">
              <button
                className="linkedin-secondary min-h-9 px-4 text-sm"
                onClick={() => setEditing(true)}
                type="button"
              >
                <Edit2 className="h-4 w-4" />
                Edit profile
              </button>
              <button
                className="min-h-9 rounded-lg border border-red-300 bg-white px-3 text-sm font-semibold text-red-600 hover:bg-red-50 disabled:opacity-50"
                disabled={busy}
                onClick={() => void deleteAccount()}
                title="Delete account"
                type="button"
              >
                <Trash2 className="h-4 w-4" />
              </button>
            </div>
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

type ExperienceEntry = {
  company: string;
  title: string;
  start_date: string;
  start_month: string;
  start_year: string;
  end_date: string;
  end_month: string;
  end_year: string;
  description: string;
  currently_working_here: boolean;
};

type EducationEntry = {
  school: string;
  degree: string;
  field_of_study: string;
  start_year: string;
  end_year: string;
};

const MONTH_OPTIONS = [
  { value: "01", label: "January" },
  { value: "02", label: "February" },
  { value: "03", label: "March" },
  { value: "04", label: "April" },
  { value: "05", label: "May" },
  { value: "06", label: "June" },
  { value: "07", label: "July" },
  { value: "08", label: "August" },
  { value: "09", label: "September" },
  { value: "10", label: "October" },
  { value: "11", label: "November" },
  { value: "12", label: "December" },
];

const LOCATION_OPTIONS = [
  "San Jose, CA",
  "San Francisco, CA",
  "Seattle, WA",
  "Austin, TX",
  "New York, NY",
  "Los Angeles, CA",
  "Boston, MA",
  "Chicago, IL",
  "Remote",
];

const SKILL_OPTIONS = [
  "Python",
  "Java",
  "JavaScript",
  "TypeScript",
  "React",
  "Node.js",
  "FastAPI",
  "SQL",
  "MySQL",
  "MongoDB",
  "Kafka",
  "Docker",
  "Kubernetes",
  "AWS",
  "Machine Learning",
];

const MIN_YEAR = 1950;
const MAX_YEAR = new Date().getFullYear() + 5;
const YEAR_OPTIONS = Array.from({ length: MAX_YEAR - MIN_YEAR + 1 }, (_, i) =>
  String(MAX_YEAR - i),
);

function locationDisplayValue(location: string | null | undefined): string {
  if (!location) return "";
  try {
    const parsed = JSON.parse(location) as Record<string, string>;
    return [parsed.city, parsed.state, parsed.country].filter(Boolean).join(", ");
  } catch {
    return location;
  }
}

function monthInputValue(value: unknown): string {
  const text = String(value ?? "").trim();
  if (!text) return "";

  const monthMatch = text.match(/^(\d{4})-(\d{2})(?:-\d{2}.*)?$/);
  if (monthMatch) return `${monthMatch[1]}-${monthMatch[2]}`;

  const parsed = new Date(text);
  if (Number.isNaN(parsed.getTime())) return "";

  const year = parsed.getFullYear();
  const month = String(parsed.getMonth() + 1).padStart(2, "0");
  return `${year}-${month}`;
}

function monthYearParts(value: unknown): { month: string; year: string } {
  const normalized = monthInputValue(value);
  if (!normalized) return { month: "", year: "" };
  const [year, month] = normalized.split("-");
  return { month: month ?? "", year: year ?? "" };
}

function monthYearValue(year: string, month: string): string {
  return year && month ? `${year}-${month}` : "";
}

function yearInputValue(value: unknown): string {
  const match = String(value ?? "").match(/\b(?:19|20|21)\d{2}\b/);
  return match?.[0] ?? "";
}

function EditProfileModal({ profile, busy, onSave, onClose }: EditProfileModalProps) {
  const [firstName, setFirstName] = useState(profile?.first_name ?? "");
  const [lastName, setLastName] = useState(profile?.last_name ?? "");
  const [headline, setHeadline] = useState(profile?.headline ?? "");
  const [about, setAbout] = useState(profile?.about ?? "");
  const [location, setLocation] = useState(locationDisplayValue(profile?.location));
  const [skills, setSkills] = useState<string[]>(profile?.skills ?? []);
  const [customSkill, setCustomSkill] = useState("");
  const [phone, setPhone] = useState(profile?.phone ?? "");
  const [photoUrl, setPhotoUrl] = useState(profile?.profile_photo_url ?? "");
  const [resumeText, setResumeText] = useState(profile?.resume_text ?? "");
  const [experience, setExperience] = useState<ExperienceEntry[]>(() =>
    (profile?.experience ?? []).map((e) => {
      const entry = e as Record<string, unknown>;
      const rawEndDate = String(entry.end_date ?? "").trim();
      const start = monthYearParts(entry.start_date);
      const end = monthYearParts(entry.end_date);
      return {
        company: String(entry.company ?? ""),
        title: String(entry.title ?? ""),
        start_date: monthYearValue(start.year, start.month),
        start_month: start.month,
        start_year: start.year,
        end_date: monthYearValue(end.year, end.month),
        end_month: end.month,
        end_year: end.year,
        description: String(entry.description ?? ""),
        currently_working_here: rawEndDate === "" || rawEndDate.toLowerCase() === "present",
      };
    }),
  );
  const [education, setEducation] = useState<EducationEntry[]>(() =>
    (profile?.education ?? []).map((e) => ({
      school: String((e as Record<string, unknown>).school ?? ""),
      degree: String((e as Record<string, unknown>).degree ?? ""),
      field_of_study: String((e as Record<string, unknown>).field_of_study ?? ""),
      start_year: yearInputValue((e as Record<string, unknown>).start_year),
      end_year: yearInputValue((e as Record<string, unknown>).end_year),
    })),
  );

  const addExp = () =>
    setExperience((prev) => [
      ...prev,
      {
        company: "",
        title: "",
        start_date: "",
        start_month: "",
        start_year: "",
        end_date: "",
        end_month: "",
        end_year: "",
        description: "",
        currently_working_here: false,
      },
    ]);
  const removeExp = (i: number) =>
    setExperience((prev) => prev.filter((_, idx) => idx !== i));
  const updateExp = (
    i: number,
    field: "company" | "title" | "description",
    value: string,
  ) =>
    setExperience((prev) =>
      prev.map((entry, idx) => (idx === i ? { ...entry, [field]: value } : entry)),
    );
  const updateExpDate = (
    i: number,
    field: "start_date" | "end_date",
    part: "month" | "year",
    value: string,
  ) =>
    setExperience((prev) =>
      prev.map((entry, idx) => {
        if (idx !== i) return entry;

        if (field === "start_date") {
          const startMonth = part === "month" ? value : entry.start_month;
          const startYear = part === "year" ? value : entry.start_year;
          return {
            ...entry,
            start_month: startMonth,
            start_year: startYear,
            start_date: monthYearValue(startYear, startMonth),
          };
        }

        const endMonth = part === "month" ? value : entry.end_month;
        const endYear = part === "year" ? value : entry.end_year;
        return {
          ...entry,
          end_month: endMonth,
          end_year: endYear,
          end_date: monthYearValue(endYear, endMonth),
        };
      }),
    );
  const toggleCurrentExp = (i: number, checked: boolean) =>
    setExperience((prev) =>
      prev.map((entry, idx) =>
        idx === i
          ? {
              ...entry,
              currently_working_here: checked,
              end_date: checked ? "" : entry.end_date,
              end_month: checked ? "" : entry.end_month,
              end_year: checked ? "" : entry.end_year,
            }
          : entry,
      ),
    );

  const addEdu = () =>
    setEducation((prev) => [
      ...prev,
      { school: "", degree: "", field_of_study: "", start_year: "", end_year: "" },
    ]);
  const removeEdu = (i: number) =>
    setEducation((prev) => prev.filter((_, idx) => idx !== i));
  const updateEdu = (i: number, field: keyof EducationEntry, value: string) =>
    setEducation((prev) =>
      prev.map((entry, idx) => (idx === i ? { ...entry, [field]: value } : entry)),
    );

  const addSkill = (value: string) => {
    const normalized = value.trim();
    if (!normalized) return;
    setSkills((prev) =>
      prev.some((skill) => skill.toLowerCase() === normalized.toLowerCase())
        ? prev
        : [...prev, normalized],
    );
  };

  const removeSkill = (value: string) => {
    setSkills((prev) => prev.filter((skill) => skill !== value));
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    const experiencePayload = experience.map(({ currently_working_here, ...entry }) => ({
      company: entry.company,
      title: entry.title,
      start_date: monthYearValue(entry.start_year, entry.start_month),
      end_date: currently_working_here ? "" : monthYearValue(entry.end_year, entry.end_month),
      description: entry.description,
    }));
    onSave({
      first_name: firstName.trim() || undefined,
      last_name: lastName.trim() || undefined,
      headline: headline.trim() || undefined,
      about: about.trim() || undefined,
      location: location.trim() || undefined,
      skills,
      phone: phone.trim() || undefined,
      profile_photo_url: photoUrl.trim() || undefined,
      resume_text: resumeText.trim() || undefined,
      experience: experiencePayload.length > 0 ? experiencePayload : undefined,
      education: education.length > 0 ? education : undefined,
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
          {/* Basic info */}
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
            Phone
            <input
              className="linkedin-input"
              onChange={(e) => setPhone(e.target.value)}
              placeholder="e.g. +1 555 123 4567"
              type="tel"
              value={phone}
            />
          </label>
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
              rows={3}
              value={about}
            />
          </label>
          <label className="linkedin-label">
            Location
            <input
              className="linkedin-input"
              list="profile-location-options"
              onChange={(e) => setLocation(e.target.value)}
              placeholder="e.g. San Francisco, CA"
              value={location}
            />
            <datalist id="profile-location-options">
              {LOCATION_OPTIONS.map((option) => (
                <option key={option} value={option} />
              ))}
            </datalist>
          </label>
          <div className="grid gap-2">
            <label className="linkedin-label">
              Skills
              <select
                className="linkedin-input"
                defaultValue=""
                onChange={(e) => {
                  addSkill(e.target.value);
                  e.target.value = "";
                }}
              >
                <option value="">Select a common skill</option>
                {SKILL_OPTIONS.map((option) => (
                  <option key={option} value={option}>
                    {option}
                  </option>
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
                  {skill} x
                </button>
              ))}
              {skills.length === 0 ? (
                <p className="text-xs font-semibold text-linkedin-muted">
                  Add skills from the dropdown or enter your own below.
                </p>
              ) : null}
            </div>
            <label className="linkedin-label">
              Add custom skill
              <div className="flex gap-2">
                <input
                  className="linkedin-input"
                  onChange={(e) => setCustomSkill(e.target.value)}
                  placeholder="Type a custom skill"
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
            </label>
          </div>
          <label className="linkedin-label">
            Profile Photo URL
            <input
              className="linkedin-input"
              onChange={(e) => setPhotoUrl(e.target.value)}
              placeholder="https://example.com/photo.jpg"
              type="url"
              value={photoUrl}
            />
          </label>
          <label className="linkedin-label">
            Resume / Summary
            <textarea
              className="linkedin-textarea"
              onChange={(e) => setResumeText(e.target.value)}
              placeholder="Paste your resume or write a professional summary..."
              rows={4}
              value={resumeText}
            />
          </label>

          {/* Experience */}
          <div>
            <div className="mb-2 flex items-center justify-between">
              <span className="text-sm font-bold text-linkedin-text">Experience</span>
              <button
                className="linkedin-ghost min-h-7 px-3 text-xs"
                onClick={addExp}
                type="button"
              >
                + Add
              </button>
            </div>
            <div className="grid gap-3">
              {experience.map((exp, i) => (
                <div
                  className="grid gap-2 rounded-lg border border-linkedin-border p-3"
                  key={i}
                >
                  <div className="grid grid-cols-2 gap-2">
                    <label className="linkedin-label">
                      Title
                      <input
                        className="linkedin-input"
                        onChange={(e) => updateExp(i, "title", e.target.value)}
                        placeholder="Software Engineer"
                        value={exp.title}
                      />
                    </label>
                    <label className="linkedin-label">
                      Company
                      <input
                        className="linkedin-input"
                        onChange={(e) => updateExp(i, "company", e.target.value)}
                        placeholder="Acme Corp"
                        value={exp.company}
                      />
                    </label>
                  </div>
                  <div className="grid grid-cols-2 gap-2">
                    <label className="linkedin-label">
                      Start date
                      <span className="grid grid-cols-[minmax(0,1.15fr)_minmax(0,0.85fr)] gap-2">
                        <select
                          className="linkedin-input"
                          onChange={(e) =>
                            updateExpDate(i, "start_date", "month", e.target.value)
                          }
                          value={exp.start_month}
                        >
                          <option value="">Month</option>
                          {MONTH_OPTIONS.map((month) => (
                            <option key={month.value} value={month.value}>
                              {month.label}
                            </option>
                          ))}
                        </select>
                        <select
                          className="linkedin-input"
                          onChange={(e) =>
                            updateExpDate(i, "start_date", "year", e.target.value)
                          }
                          value={exp.start_year}
                        >
                          <option value="">Year</option>
                          {YEAR_OPTIONS.map((year) => (
                            <option key={year} value={year}>
                              {year}
                            </option>
                          ))}
                        </select>
                      </span>
                    </label>
                    <label className="linkedin-label">
                      End date
                      <span className="grid grid-cols-[minmax(0,1.15fr)_minmax(0,0.85fr)] gap-2">
                        <select
                          className="linkedin-input"
                          disabled={exp.currently_working_here}
                          onChange={(e) =>
                            updateExpDate(i, "end_date", "month", e.target.value)
                          }
                          value={exp.end_month}
                        >
                          <option value="">Month</option>
                          {MONTH_OPTIONS.map((month) => (
                            <option key={month.value} value={month.value}>
                              {month.label}
                            </option>
                          ))}
                        </select>
                        <select
                          className="linkedin-input"
                          disabled={exp.currently_working_here}
                          onChange={(e) =>
                            updateExpDate(i, "end_date", "year", e.target.value)
                          }
                          value={exp.end_year}
                        >
                          <option value="">Year</option>
                          {YEAR_OPTIONS.map((year) => (
                            <option key={year} value={year}>
                              {year}
                            </option>
                          ))}
                        </select>
                      </span>
                    </label>
                  </div>
                  <label className="flex items-center gap-2 text-sm font-semibold text-linkedin-muted">
                    <input
                      checked={exp.currently_working_here}
                      className="h-4 w-4 accent-linkedin-blue"
                      onChange={(e) => toggleCurrentExp(i, e.target.checked)}
                      type="checkbox"
                    />
                    Currently working here
                  </label>
                  <label className="linkedin-label">
                    Description
                    <textarea
                      className="linkedin-textarea"
                      onChange={(e) => updateExp(i, "description", e.target.value)}
                      placeholder="What did you accomplish?"
                      rows={2}
                      value={exp.description}
                    />
                  </label>
                  <button
                    className="ml-auto text-xs font-semibold text-red-500 hover:underline"
                    onClick={() => removeExp(i)}
                    type="button"
                  >
                    Remove
                  </button>
                </div>
              ))}
            </div>
          </div>

          {/* Education */}
          <div>
            <div className="mb-2 flex items-center justify-between">
              <span className="text-sm font-bold text-linkedin-text">Education</span>
              <button
                className="linkedin-ghost min-h-7 px-3 text-xs"
                onClick={addEdu}
                type="button"
              >
                + Add
              </button>
            </div>
            <div className="grid gap-3">
              {education.map((edu, i) => (
                <div
                  className="grid gap-2 rounded-lg border border-linkedin-border p-3"
                  key={i}
                >
                  <label className="linkedin-label">
                    School
                    <input
                      className="linkedin-input"
                      onChange={(e) => updateEdu(i, "school", e.target.value)}
                      placeholder="University of..."
                      value={edu.school}
                    />
                  </label>
                  <div className="grid grid-cols-2 gap-2">
                    <label className="linkedin-label">
                      Degree
                      <input
                        className="linkedin-input"
                        onChange={(e) => updateEdu(i, "degree", e.target.value)}
                        placeholder="B.S."
                        value={edu.degree}
                      />
                    </label>
                    <label className="linkedin-label">
                      Field of study
                      <input
                        className="linkedin-input"
                        onChange={(e) => updateEdu(i, "field_of_study", e.target.value)}
                        placeholder="Computer Science"
                        value={edu.field_of_study}
                      />
                    </label>
                  </div>
                  <div className="grid grid-cols-2 gap-2">
                    <label className="linkedin-label">
                      Start year
                      <select
                        className="linkedin-input"
                        onChange={(e) => updateEdu(i, "start_year", e.target.value)}
                        value={edu.start_year}
                      >
                        <option value="">Year</option>
                        {YEAR_OPTIONS.map((year) => (
                          <option key={year} value={year}>
                            {year}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label className="linkedin-label">
                      End year
                      <select
                        className="linkedin-input"
                        onChange={(e) => updateEdu(i, "end_year", e.target.value)}
                        value={edu.end_year}
                      >
                        <option value="">Year</option>
                        {YEAR_OPTIONS.map((year) => (
                          <option key={year} value={year}>
                            {year}
                          </option>
                        ))}
                      </select>
                    </label>
                  </div>
                  <button
                    className="ml-auto text-xs font-semibold text-red-500 hover:underline"
                    onClick={() => removeEdu(i)}
                    type="button"
                  >
                    Remove
                  </button>
                </div>
              ))}
            </div>
          </div>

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
