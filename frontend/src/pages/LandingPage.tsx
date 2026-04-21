import { ArrowRight, Briefcase, FileText, Users } from "lucide-react";
import { Link } from "react-router-dom";

const topics = [
  "Engineering",
  "Business Development",
  "Finance",
  "Healthcare",
  "Marketing",
  "Remote Work",
  "Salary Trends",
  "Interview Prep",
];

export function LandingPage() {
  return (
    <main className="mx-auto grid min-h-[calc(100vh-76px)] w-full max-w-6xl grid-cols-[minmax(0,1fr)_minmax(340px,0.82fr)] items-center gap-12 px-5 pb-14 pt-6 max-lg:grid-cols-1">
      <section className="py-8">
        <h1 className="max-w-2xl text-6xl font-light leading-[1.08] text-[#8f5849] max-sm:text-4xl">
          Welcome to your professional community
        </h1>
        <div className="mt-9 flex flex-wrap gap-3">
          <Link className="linkedin-primary min-h-12 px-7 text-base" to="/signup">
            Join now
            <ArrowRight className="h-5 w-5" />
          </Link>
          <Link className="linkedin-secondary min-h-12 px-7 text-base" to="/login">
            Sign in
          </Link>
        </div>

        <section className="mt-12">
          <h2 className="text-2xl font-normal text-linkedin-text">
            Explore top LinkedIn content
          </h2>
          <div className="mt-5 flex max-w-2xl flex-wrap gap-3">
            {topics.map((topic) => (
              <button className="linkedin-pill" key={topic} type="button">
                {topic}
              </button>
            ))}
          </div>
        </section>
      </section>

      <section
        className="relative min-h-[470px] overflow-hidden rounded-lg bg-[#e7f3ff] p-6 shadow-linkedin-soft max-lg:min-h-[360px]"
        aria-label="Professional community preview"
      >
        <div className="absolute left-8 top-8 w-64 rounded-lg bg-white p-4 shadow-linkedin">
          <div className="flex items-center gap-3">
            <span className="grid h-12 w-12 place-items-center rounded-full bg-linkedin-blue text-lg font-black text-white">
              in
            </span>
            <div>
              <p className="font-bold text-linkedin-text">Your profile</p>
              <p className="text-sm font-semibold text-linkedin-muted">
                Professional identity
              </p>
            </div>
          </div>
          <div className="mt-4 h-2 rounded-full bg-neutral-200" />
          <div className="mt-2 h-2 w-2/3 rounded-full bg-neutral-200" />
        </div>

        <div className="absolute right-6 top-28 w-72 rounded-lg border border-linkedin-border bg-white p-5 shadow-linkedin-soft">
          <div className="flex items-center gap-3 text-linkedin-blue">
            <Briefcase className="h-6 w-6" />
            <p className="font-bold text-linkedin-text">Senior React Engineer</p>
          </div>
          <p className="mt-3 text-sm font-semibold text-linkedin-muted">
            San Jose, CA · Hybrid
          </p>
          <div className="mt-4 flex gap-2">
            <span className="rounded-full bg-linkedin-blue-light px-3 py-1 text-xs font-bold text-linkedin-blue">
              TypeScript
            </span>
            <span className="rounded-full bg-emerald-50 px-3 py-1 text-xs font-bold text-linkedin-success">
              FastAPI
            </span>
          </div>
        </div>

        <div className="absolute bottom-12 left-12 w-72 rounded-lg border border-linkedin-border bg-white p-5 shadow-linkedin-soft">
          <div className="flex items-center gap-3">
            <Users className="h-6 w-6 text-linkedin-teal" />
            <p className="font-bold text-linkedin-text">Recruiter activity</p>
          </div>
          <div className="mt-4 grid gap-3">
            <div className="flex items-center justify-between text-sm font-semibold">
              <span className="text-linkedin-muted">Applications</span>
              <span className="text-linkedin-text">248</span>
            </div>
            <div className="h-2 rounded-full bg-neutral-200">
              <div className="h-2 w-3/4 rounded-full bg-linkedin-blue" />
            </div>
          </div>
        </div>

        <div className="absolute bottom-24 right-12 grid h-20 w-20 place-items-center rounded-full bg-white shadow-linkedin">
          <FileText className="h-9 w-9 text-linkedin-blue" />
        </div>
      </section>
    </main>
  );
}
