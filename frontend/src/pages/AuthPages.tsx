import { FormEvent, useMemo, useState, type ReactNode } from "react";
import { BriefcaseBusiness, Loader2, Lock, Mail, ShieldCheck, UserRound } from "lucide-react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { Feedback } from "../components/Feedback";
import { LinkedInLogo } from "../components/Logo";
import { useAuth } from "../context/AuthContext";
import { ApiError } from "../services/api";

type AuthRole = "member" | "recruiter";
type AuthMode = "login" | "signup";

function describeError(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "Something went wrong.";
}

function authRoute(mode: AuthMode, role: AuthRole): string {
  if (mode === "login") {
    return role === "member" ? "/login" : "/recruiter/login";
  }
  return role === "member" ? "/signup" : "/recruiter/signup";
}

function authModeLabel(mode: AuthMode): string {
  return mode === "login" ? "Sign in" : "Sign up";
}

function AuthFrame({
  title,
  subtitle,
  activeRole,
  mode,
  children,
}: {
  title: string;
  subtitle?: string;
  activeRole: AuthRole;
  mode: AuthMode;
  children: ReactNode;
}) {
  const actionLabel = authModeLabel(mode);

  return (
    <main className="grid min-h-[calc(100vh-76px)] place-items-center px-4 py-10">
      <section className="w-full max-w-xl">
        <div className="mb-7 flex justify-center">
          <LinkedInLogo />
        </div>
        <div className="linkedin-card overflow-hidden shadow-linkedin">
          <div className="border-b border-linkedin-border bg-gradient-to-br from-white via-linkedin-card to-linkedin-blue-light/30 px-7 py-6">
            <p className="text-xs font-bold uppercase tracking-[0.2em] text-linkedin-blue">
              {actionLabel}
            </p>
            <h1 className="mt-2 text-3xl font-semibold text-linkedin-text">{title}</h1>
            {subtitle ? (
              <p className="mt-2 text-sm font-semibold text-linkedin-muted">
                {subtitle}
              </p>
            ) : null}
          </div>

          <div className="px-7 py-6">
            <div className="grid gap-3 sm:grid-cols-2">
              <RoleCard
                active={activeRole === "member"}
                description="Build your network, discover jobs, and stay visible."
                icon={UserRound}
                role="member"
                to={authRoute(mode, "member")}
              />
              <RoleCard
                active={activeRole === "recruiter"}
                description="Manage hiring, review candidates, and run outreach."
                icon={BriefcaseBusiness}
                role="recruiter"
                to={authRoute(mode, "recruiter")}
              />
            </div>
            <div className="mt-6">{children}</div>
          </div>
        </div>
      </section>
    </main>
  );
}

function RoleCard({
  active,
  description,
  icon: Icon,
  role,
  to,
}: {
  active: boolean;
  description: string;
  icon: typeof UserRound;
  role: AuthRole;
  to: string;
}) {
  return (
    <Link
      className={[
        "rounded-xl border p-4 transition",
        active
          ? "border-linkedin-blue bg-linkedin-blue-light/40 shadow-linkedin-soft"
          : "border-linkedin-border bg-white hover:border-linkedin-blue/50 hover:bg-linkedin-card",
      ].join(" ")}
      to={to}
    >
      <div className="flex items-start gap-3">
        <span
          className={[
            "grid h-10 w-10 shrink-0 place-items-center rounded-full",
            active ? "bg-linkedin-blue text-white" : "bg-linkedin-blue-light text-linkedin-blue",
          ].join(" ")}
        >
          <Icon className="h-5 w-5" />
        </span>
        <div>
          <p className="text-sm font-bold uppercase tracking-[0.18em] text-linkedin-muted">
            {role}
          </p>
          <p className="mt-1 text-sm font-semibold text-linkedin-text">{description}</p>
        </div>
      </div>
    </Link>
  );
}

function AuthFooter({ mode, role }: { mode: AuthMode; role: AuthRole }) {
  if (mode === "login") {
    return (
      <p className="mt-6 text-center text-sm font-semibold text-linkedin-muted">
        Need an account?{" "}
        <Link
          className="font-bold text-linkedin-blue hover:underline"
          to={authRoute("signup", role)}
        >
          Create one
        </Link>
      </p>
    );
  }

  return (
    <p className="mt-6 text-center text-sm font-semibold text-linkedin-muted">
      Already have an account?{" "}
      <Link
        className="font-bold text-linkedin-blue hover:underline"
        to={authRoute("login", role)}
      >
        Sign in
      </Link>
    </p>
  );
}

function useAuthRouteMode(mode: AuthMode): AuthRole {
  const location = useLocation();
  return useMemo(
    () => (location.pathname.startsWith("/recruiter/") ? "recruiter" : "member"),
    [location.pathname, mode],
  );
}

function MemberLoginForm() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setMessage(null);
    try {
      await login(email, password);
      navigate("/home", { replace: true });
    } catch (error) {
      setMessage(describeError(error));
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <form className="grid gap-4" onSubmit={submit}>
        <label className="linkedin-label">
          Email
          <span className="relative">
            <Mail className="pointer-events-none absolute left-3 top-3.5 h-5 w-5 text-linkedin-muted" />
            <input
              autoComplete="email"
              className="linkedin-input pl-10"
              onChange={(event) => setEmail(event.currentTarget.value)}
              required
              type="email"
              value={email}
            />
          </span>
        </label>
        <label className="linkedin-label">
          Password
          <span className="relative">
            <Lock className="pointer-events-none absolute left-3 top-3.5 h-5 w-5 text-linkedin-muted" />
            <input
              autoComplete="current-password"
              className="linkedin-input pl-10"
              minLength={6}
              onChange={(event) => setPassword(event.currentTarget.value)}
              required
              type="password"
              value={password}
            />
          </span>
        </label>
        <Feedback message={message} tone="error" />
        <button className="linkedin-primary min-h-12 text-base" disabled={busy} type="submit">
          {busy ? <Loader2 className="h-5 w-5 animate-spin" /> : <UserRound className="h-5 w-5" />}
          Sign in as member
        </button>
      </form>
      <AuthFooter mode="login" role="member" />
    </>
  );
}

function RecruiterLoginForm() {
  const { recruiterLogin } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setMessage(null);
    try {
      await recruiterLogin(email, password);
      navigate("/recruiter/dashboard", { replace: true });
    } catch (error) {
      setMessage(describeError(error));
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <form className="grid gap-4" onSubmit={submit}>
        <label className="linkedin-label">
          Work email
          <input
            autoComplete="email"
            className="linkedin-input"
            onChange={(event) => setEmail(event.currentTarget.value)}
            required
            type="email"
            value={email}
          />
        </label>
        <label className="linkedin-label">
          Password
          <input
            autoComplete="current-password"
            className="linkedin-input"
            minLength={6}
            onChange={(event) => setPassword(event.currentTarget.value)}
            required
            type="password"
            value={password}
          />
        </label>
        <Feedback message={message} tone="error" />
        <button className="linkedin-primary min-h-12 text-base" disabled={busy} type="submit">
          {busy ? (
            <Loader2 className="h-5 w-5 animate-spin" />
          ) : (
            <ShieldCheck className="h-5 w-5" />
          )}
          Sign in as recruiter
        </button>
      </form>
      <AuthFooter mode="login" role="recruiter" />
    </>
  );
}

function MemberSignupForm() {
  const { signup } = useAuth();
  const navigate = useNavigate();
  const [firstName, setFirstName] = useState("");
  const [lastName, setLastName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [location, setLocation] = useState("");
  const [industry, setIndustry] = useState("");
  const [dob, setDob] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setMessage(null);
    try {
      await signup({
        firstName,
        lastName,
        email,
        password,
        location,
        headline: industry,
      });
      navigate("/home", { replace: true });
    } catch (error) {
      setMessage(describeError(error));
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <form className="grid gap-4" onSubmit={submit}>
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="linkedin-label">
            First name
            <input
              autoComplete="given-name"
              className="linkedin-input"
              onChange={(event) => setFirstName(event.currentTarget.value)}
              required
              type="text"
              value={firstName}
            />
          </label>
          <label className="linkedin-label">
            Last name
            <input
              autoComplete="family-name"
              className="linkedin-input"
              onChange={(event) => setLastName(event.currentTarget.value)}
              required
              type="text"
              value={lastName}
            />
          </label>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <label className="linkedin-label">
            Field of work / Industry
            <input
              className="linkedin-input"
              onChange={(event) => setIndustry(event.currentTarget.value)}
              placeholder="e.g. Software Engineering"
              required
              type="text"
              value={industry}
            />
          </label>
          <label className="linkedin-label">
            Date of birth
            <input
              className="linkedin-input"
              onChange={(event) => setDob(event.currentTarget.value)}
              required
              type="date"
              value={dob}
            />
          </label>
        </div>

        <label className="linkedin-label">
          Location
          <input
            autoComplete="address-level2"
            className="linkedin-input"
            onChange={(event) => setLocation(event.currentTarget.value)}
            placeholder="City, State"
            required
            type="text"
            value={location}
          />
        </label>

        <label className="linkedin-label">
          Email
          <span className="relative">
            <Mail className="pointer-events-none absolute left-3 top-3.5 h-5 w-5 text-linkedin-muted" />
            <input
              autoComplete="email"
              className="linkedin-input pl-10"
              onChange={(event) => setEmail(event.currentTarget.value)}
              required
              type="email"
              value={email}
            />
          </span>
        </label>

        <label className="linkedin-label">
          Password
          <span className="relative">
            <Lock className="pointer-events-none absolute left-3 top-3.5 h-5 w-5 text-linkedin-muted" />
            <input
              autoComplete="new-password"
              className="linkedin-input pl-10"
              minLength={6}
              onChange={(event) => setPassword(event.currentTarget.value)}
              required
              type="password"
              value={password}
            />
          </span>
        </label>

        <Feedback message={message} tone="error" />
        <button className="linkedin-primary min-h-12 text-base" disabled={busy} type="submit">
          {busy ? <Loader2 className="h-5 w-5 animate-spin" /> : <ShieldCheck className="h-5 w-5" />}
          Agree & Join
        </button>
      </form>
      <AuthFooter mode="signup" role="member" />
    </>
  );
}

function RecruiterSignupForm() {
  const { recruiterSignup } = useAuth();
  const navigate = useNavigate();
  const [firstName, setFirstName] = useState("");
  const [lastName, setLastName] = useState("");
  const [companyName, setCompanyName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setMessage(null);
    try {
      await recruiterSignup({
        firstName,
        lastName,
        email,
        password,
        companyName,
      });
      navigate("/recruiter/dashboard", { replace: true });
    } catch (error) {
      setMessage(describeError(error));
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <form className="grid gap-4" onSubmit={submit}>
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="linkedin-label">
            First name
            <input
              autoComplete="given-name"
              className="linkedin-input"
              onChange={(event) => setFirstName(event.currentTarget.value)}
              required
              type="text"
              value={firstName}
            />
          </label>
          <label className="linkedin-label">
            Last name
            <input
              autoComplete="family-name"
              className="linkedin-input"
              onChange={(event) => setLastName(event.currentTarget.value)}
              required
              type="text"
              value={lastName}
            />
          </label>
        </div>
        <label className="linkedin-label">
          Company name
          <input
            autoComplete="organization"
            className="linkedin-input"
            onChange={(event) => setCompanyName(event.currentTarget.value)}
            required
            type="text"
            value={companyName}
          />
        </label>
        <label className="linkedin-label">
          Work email
          <input
            autoComplete="email"
            className="linkedin-input"
            onChange={(event) => setEmail(event.currentTarget.value)}
            required
            type="email"
            value={email}
          />
        </label>
        <label className="linkedin-label">
          Password
          <input
            autoComplete="new-password"
            className="linkedin-input"
            minLength={6}
            onChange={(event) => setPassword(event.currentTarget.value)}
            required
            type="password"
            value={password}
          />
        </label>
        <Feedback message={message} tone="error" />
        <button className="linkedin-primary min-h-12 text-base" disabled={busy} type="submit">
          {busy ? (
            <Loader2 className="h-5 w-5 animate-spin" />
          ) : (
            <BriefcaseBusiness className="h-5 w-5" />
          )}
          Create recruiter account
        </button>
      </form>
      <AuthFooter mode="signup" role="recruiter" />
    </>
  );
}

export function LoginPage() {
  const role = useAuthRouteMode("login");

  return (
    <AuthFrame
      activeRole={role}
      mode="login"
      subtitle={
        role === "member"
          ? "Stay updated on your professional world."
          : "Review applicants, hiring signals, and AI outreach in one place."
      }
      title={role === "member" ? "Welcome back" : "Recruiter sign in"}
    >
      {role === "member" ? <MemberLoginForm /> : <RecruiterLoginForm />}
    </AuthFrame>
  );
}

export function SignupPage() {
  const role = useAuthRouteMode("signup");

  return (
    <AuthFrame
      activeRole={role}
      mode="signup"
      subtitle={
        role === "member"
          ? "Create your profile and start building momentum."
          : "Set up your hiring workspace with the existing recruiter backend flow."
      }
      title={role === "member" ? "Join LinkedIn" : "Create recruiter account"}
    >
      {role === "member" ? <MemberSignupForm /> : <RecruiterSignupForm />}
    </AuthFrame>
  );
}

export function RecruiterLoginPage() {
  return <LoginPage />;
}

export function RecruiterSignupPage() {
  return <SignupPage />;
}
