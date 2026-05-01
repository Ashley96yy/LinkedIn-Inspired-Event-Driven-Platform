import { useState, type FormEvent } from "react";
import { Loader2, Plus, Sparkles, X } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { EmptyState } from "../../components/EmptyState";
import { Feedback } from "../../components/Feedback";
import { StatusPill } from "../../components/StatusPill";
import { useAuth } from "../../context/AuthContext";
import { useRecruiterJobs } from "../../hooks/recruiter/useRecruiterJobs";
import { ApiError, api } from "../../services/api";
import { formatLocation, formatNumber, humanize, jobCompanyLabel, shortId, truncate } from "../../utils/formatting";

function describeError(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "Something went wrong.";
}

export function JobPostingsPage() {
  const navigate = useNavigate();
  const { session } = useAuth();
  const { jobs, busy, error, setError, message, setMessage, createJob, closeJob } =
    useRecruiterJobs();
  const [showCreateJob, setShowCreateJob] = useState(false);

  const triggerAi = async (jobId: string) => {
    if (!session) return;
    setError(null);
    setMessage(null);
    try {
      const task = await api.submitAiTask(jobId, session.id, session.token);
      setMessage(`AI shortlist task ${shortId(task.task_id)} queued.`);
      navigate(`/recruiter/ai/${task.task_id}`);
    } catch (taskError) {
      setError(describeError(taskError));
    }
  };

  return (
    <div className="grid gap-6">
      <Feedback message={message} />
      <Feedback message={error} tone="error" />
      {busy ? (
        <p className="linkedin-card p-5 text-sm font-semibold text-linkedin-muted">
          Loading recruiter workspace...
        </p>
      ) : null}

      <section className="linkedin-card p-5">
        <div className="mb-4 flex items-center justify-between gap-3">
          <div>
            <p className="text-xs font-bold uppercase text-linkedin-blue">Recruiter Dashboard</p>
            <h1 className="text-2xl font-bold text-linkedin-text">Posted jobs</h1>
          </div>
          <div className="flex items-center gap-3">
            <span className="text-sm font-semibold text-linkedin-muted">{jobs.length} jobs</span>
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
            <article
              className="grid gap-3 rounded-lg border border-linkedin-border bg-white p-4 text-left"
              key={job.job_id}
            >
              <div className="flex items-start justify-between gap-3">
                <div>
                  <h2 className="font-bold text-linkedin-text">{job.title}</h2>
                  <p className="text-sm font-semibold text-linkedin-muted">{jobCompanyLabel(job)}</p>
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
                      onClick={() => void closeJob(job.job_id)}
                      title="Close this job"
                      type="button"
                    >
                      <X className="h-3.5 w-3.5" />
                    </button>
                  ) : null}
                </div>
              </div>
              <p className="text-sm text-linkedin-muted">{truncate(job.description, 130)}</p>
              <div className="flex flex-wrap gap-3 text-xs font-bold text-linkedin-muted">
                <span>{formatNumber(job.applicants_count)} applicants</span>
                <span>{formatNumber(job.views_count)} all-time views</span>
                <span>{humanize(job.work_mode)}</span>
              </div>
              <div className="mt-1 flex flex-wrap gap-2">
                <Link
                  className="linkedin-secondary min-h-9 px-3 text-xs"
                  to={`/recruiter/jobs/${job.job_id}/applicants`}
                >
                  View applicants
                </Link>
                <button
                  className="linkedin-primary min-h-9 px-3 text-xs"
                  disabled={busy}
                  onClick={() => void triggerAi(job.job_id)}
                  type="button"
                >
                  {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
                  Run AI shortlist
                </button>
              </div>
            </article>
          ))}
          {jobs.length === 0 ? <EmptyState>No jobs returned for this recruiter.</EmptyState> : null}
        </div>
      </section>

      {showCreateJob && session ? (
        <CreateJobModal
          busy={busy}
          onClose={() => setShowCreateJob(false)}
          onCreate={async (payload) => {
            await createJob(payload);
            setShowCreateJob(false);
          }}
        />
      ) : null}
    </div>
  );
}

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
              {skills.length === 0 ? (
                <p className="text-xs font-semibold text-linkedin-muted">
                  No skills added yet. Select from the dropdown or add a custom skill below.
                </p>
              ) : null}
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
