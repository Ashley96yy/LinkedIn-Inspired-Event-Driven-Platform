import type { ComponentType, ReactNode } from "react";
import { FileText, Home, LogOut, Mail, Search, UserCircle, Users } from "lucide-react";
import { Link, Navigate, NavLink, Outlet } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import type { Role } from "../types/platform";
import { LinkedInLogo } from "./Logo";
import { MemberAvatar } from "./MemberAvatar";

/** Decode the exp claim from a JWT without any library. Returns 0 on failure. */
function getTokenExpiry(token: string | undefined): number {
  if (!token) return 0;
  try {
    const payload = JSON.parse(atob(token.split(".")[1]));
    return typeof payload.exp === "number" ? payload.exp : 0;
  } catch {
    return 0;
  }
}

function navClass({ isActive }: { isActive: boolean }) {
  return [
    "inline-flex min-h-12 items-center gap-2 border-b-2 px-2 text-sm font-semibold transition",
    isActive
      ? "border-linkedin-text text-linkedin-text"
      : "border-transparent text-linkedin-muted hover:text-linkedin-text",
  ].join(" ");
}

function AppNavLink({
  to,
  icon: Icon,
  children,
}: {
  to: string;
  icon: ComponentType<{ className?: string }>;
  children: ReactNode;
}) {
  return (
    <NavLink className={navClass} to={to}>
      <Icon className="h-5 w-5" />
      <span className="max-sm:hidden">{children}</span>
    </NavLink>
  );
}

export function PublicLayout() {
  return (
    <div className="min-h-screen bg-linkedin-background">
      <header className="mx-auto flex w-full max-w-6xl items-center justify-between gap-4 px-5 py-4">
        <LinkedInLogo />
        <nav className="flex items-center gap-2">
          <Link className="linkedin-secondary min-h-10 px-4" to="/login">
            Sign in
          </Link>
          <Link className="linkedin-primary min-h-10 px-4" to="/signup">
            Join now
          </Link>
        </nav>
      </header>
      <Outlet />
    </div>
  );
}

export function AppLayout() {
  const { session, logout } = useAuth();
  const home = session?.role === "recruiter" ? "/recruiter/dashboard" : "/home";

  return (
    <div className="min-h-screen bg-linkedin-background">
      <header className="sticky top-0 z-20 border-b border-linkedin-border bg-white/95 backdrop-blur">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-4">
          <div className="flex items-center gap-5">
            <LinkedInLogo to={home} />
            <nav className="flex items-center gap-2">
              {session?.role === "member" ? (
                <>
                  <AppNavLink icon={Home} to="/home">
                    Home
                  </AppNavLink>
                  <AppNavLink icon={Search} to="/jobs">
                    Jobs
                  </AppNavLink>
                  <AppNavLink icon={FileText} to="/applications">
                    Applications
                  </AppNavLink>
                  <AppNavLink icon={Mail} to="/messages">
                    Messaging
                  </AppNavLink>
                  <AppNavLink icon={Users} to="/network">
                    Network
                  </AppNavLink>
                </>
              ) : (
                <>
                  <AppNavLink icon={Users} to="/recruiter/dashboard">
                    Dashboard
                  </AppNavLink>
                </>
              )}
            </nav>
          </div>

          <div className="flex items-center gap-3">
            {session?.role === "member" ? (
              <Link aria-label="View profile" to="/profile">
                <MemberAvatar
                  name={session.displayName}
                  profile={session.profile}
                  size="sm"
                />
              </Link>
            ) : (
              <MemberAvatar
                name={session?.displayName}
                profile={session?.profile}
                size="sm"
              />
            )}
            <div className="hidden text-right sm:block">
              <p className="text-sm font-bold text-linkedin-text">
                {session?.displayName}
              </p>
              <p className="text-xs font-semibold capitalize text-linkedin-muted">
                {session?.profile?.headline ?? session?.role}
              </p>
            </div>
            {session?.role === "member" ? (
              <NavLink className={navClass} to="/profile">
                <UserCircle className="h-5 w-5" />
                <span className="max-sm:hidden">Profile</span>
              </NavLink>
            ) : null}
            <button className="linkedin-ghost" onClick={logout} type="button">
              <LogOut className="h-5 w-5" />
              <span className="max-md:hidden">Sign out</span>
            </button>
          </div>
        </div>
      </header>
      <main className="mx-auto w-full max-w-7xl px-4 py-6">
        <Outlet />
      </main>
    </div>
  );
}

export function ProtectedRoute({ roles }: { roles?: Role[] }) {
  const { session, logout } = useAuth();

  if (!session) return <Navigate replace to="/login" />;

  // Client-side expiry check — redirect to login if token has expired
  const expiry = getTokenExpiry(session.token);
  if (expiry > 0 && Date.now() / 1000 > expiry) {
    logout();
    return <Navigate replace to="/login" />;
  }

  if (roles && !roles.includes(session.role)) {
    return (
      <Navigate
        replace
        to={session.role === "recruiter" ? "/recruiter/dashboard" : "/home"}
      />
    );
  }

  return <Outlet />;
}

export function PublicOnlyRoute() {
  const { session } = useAuth();
  if (!session) return <Outlet />;

  return (
    <Navigate
      replace
      to={session.role === "recruiter" ? "/recruiter/dashboard" : "/home"}
    />
  );
}
