import { FormEvent, useState, type ReactNode } from "react";
import { Loader2, Lock, Mail, ShieldCheck } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { Feedback } from "../components/Feedback";
import { LinkedInLogo } from "../components/Logo";
import { useAuth } from "../context/AuthContext";
import { ApiError } from "../services/api";

function describeError(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "Something went wrong.";
}

function AuthFrame({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle?: string;
  children: ReactNode;
}) {
  return (
    <main className="grid min-h-[calc(100vh-76px)] place-items-center px-4 py-10">
      <section className="w-full max-w-md">
        <div className="mb-7 flex justify-center">
          <LinkedInLogo />
        </div>
        <div className="linkedin-card p-7 shadow-linkedin">
          <h1 className="text-3xl font-semibold text-linkedin-text">{title}</h1>
          {subtitle ? (
            <p className="mt-2 text-sm font-semibold text-linkedin-muted">
              {subtitle}
            </p>
          ) : null}
          {children}
        </div>
      </section>
    </main>
  );
}

export function LoginPage() {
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
    <AuthFrame title="Welcome Back" subtitle="Stay updated on your professional world">
      <form className="mt-6 grid gap-4" onSubmit={submit}>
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
          {busy ? <Loader2 className="h-5 w-5 animate-spin" /> : null}
          Sign in
        </button>
      </form>
      <p className="mt-6 text-center text-sm font-semibold text-linkedin-muted">
        New to LinkedIn?{" "}
        <Link className="font-bold text-linkedin-blue hover:underline" to="/signup">
          Join now
        </Link>
      </p>
      <p className="mt-3 text-center text-sm font-semibold">
        <Link className="text-linkedin-blue hover:underline" to="/recruiter/login">
          Recruiter sign in
        </Link>
      </p>
    </AuthFrame>
  );
}

export function SignupPage() {
  const { signup } = useAuth();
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
      await signup(email, password);
      navigate("/home", { replace: true });
    } catch (error) {
      setMessage(describeError(error));
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthFrame title="Join LinkedIn now — it's free!">
      <form className="mt-6 grid gap-4" onSubmit={submit}>
        <label className="linkedin-label">
          Email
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
          {busy ? <Loader2 className="h-5 w-5 animate-spin" /> : null}
          Agree & Join
        </button>
      </form>
      <p className="mt-6 text-center text-sm font-semibold text-linkedin-muted">
        Already on LinkedIn?{" "}
        <Link className="font-bold text-linkedin-blue hover:underline" to="/login">
          Sign in
        </Link>
      </p>
    </AuthFrame>
  );
}

export function RecruiterLoginPage() {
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
    <AuthFrame title="Recruiter sign in" subtitle="Review applicants and performance">
      <form className="mt-6 grid gap-4" onSubmit={submit}>
        <label className="linkedin-label">
          Email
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
          {busy ? <Loader2 className="h-5 w-5 animate-spin" /> : <ShieldCheck className="h-5 w-5" />}
          Sign in
        </button>
      </form>
      <p className="mt-6 text-center text-sm font-semibold text-linkedin-muted">
        Looking for member sign in?{" "}
        <Link className="font-bold text-linkedin-blue hover:underline" to="/login">
          Sign in here
        </Link>
      </p>
      <p className="mt-3 text-center text-sm font-semibold text-linkedin-muted">
        New to LinkedIn?{" "}
        <Link className="font-bold text-linkedin-blue hover:underline" to="/signup">
          Join now
        </Link>
      </p>
    </AuthFrame>
  );
}
