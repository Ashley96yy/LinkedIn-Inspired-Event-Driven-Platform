import {
  Bot,
  BriefcaseBusiness,
  LayoutDashboard,
  LogOut,
  Mail,
  NotebookTabs,
  Users,
} from "lucide-react";
import type { ComponentType, ReactNode } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { LinkedInLogo } from "../components/Logo";
import { useAuth } from "../context/AuthContext";
import { MemberAvatar } from "../components/MemberAvatar";

function navClass({ isActive }: { isActive: boolean }) {
  return [
    "inline-flex min-h-12 items-center gap-2 border-b-2 px-2 text-sm font-semibold transition",
    isActive
      ? "border-linkedin-text text-linkedin-text"
      : "border-transparent text-linkedin-muted hover:text-linkedin-text",
  ].join(" ");
}

function SidebarNavLink({
  to,
  icon: Icon,
  children,
  end = false,
  disabled = false,
  title,
}: {
  to: string;
  icon: ComponentType<{ className?: string }>;
  children: ReactNode;
  end?: boolean;
  disabled?: boolean;
  title?: string;
}) {
  if (disabled) {
    return (
      <button
        className="inline-flex min-h-12 cursor-not-allowed items-center gap-2 border-b-2 border-transparent px-2 text-sm font-semibold text-linkedin-muted/70"
        title={title}
        type="button"
      >
        <Icon className="h-5 w-5" />
        <span>{children}</span>
      </button>
    );
  }

  return (
    <NavLink className={navClass} end={end} to={to}>
      <Icon className="h-5 w-5" />
      <span>{children}</span>
    </NavLink>
  );
}

export function RecruiterLayout() {
  const { session, logout } = useAuth();
  const location = useLocation();
  const recruiterName = session?.displayName || "Recruiter";
  const companyLabel =
    session?.email && session.email.includes("@")
      ? `${session.email.split("@")[1]}`
      : "Company";
  const activePath = location.pathname;

  const contextCard = (() => {
    if (activePath.startsWith("/recruiter/jobs/") && activePath.includes("/applicants")) {
      return {
        title: "Applicant pipeline",
        text: "Review candidate flow, statuses, and next steps for this posting.",
        icon: NotebookTabs,
      };
    }
    if (activePath.startsWith("/recruiter/jobs")) {
      return {
        title: "Jobs focus",
        text: "Track open roles, posting quality, and application momentum.",
        icon: BriefcaseBusiness,
      };
    }
    if (activePath.startsWith("/recruiter/connections")) {
      return {
        title: "Connections focus",
        text: "Grow your recruiter network and manage relationship touchpoints.",
        icon: Users,
      };
    }
    if (activePath.startsWith("/recruiter/profile")) {
      return {
        title: "Profile focus",
        text: "Keep recruiter identity and company details polished and current.",
        icon: Users,
      };
    }
    if (activePath === "/recruiter/ai" || activePath.startsWith("/recruiter/ai/")) {
      return {
        title: "AI Copilot focus",
        text: "Monitor shortlist progress and review generated outreach drafts.",
        icon: Bot,
      };
    }
    return {
      title: "Dashboard focus",
      text: "Watch hiring performance, priorities, and recruiter activity signals.",
      icon: LayoutDashboard,
    };
  })();

  return (
    <div className="min-h-screen bg-linkedin-background">
      <header className="sticky top-0 z-20 border-b border-linkedin-border bg-white/95 backdrop-blur">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-4">
          <div className="flex items-center gap-5">
            <LinkedInLogo to="/recruiter" />
            <nav className="flex items-center gap-2">
              <SidebarNavLink end icon={LayoutDashboard} to="/recruiter">
                Dashboard
              </SidebarNavLink>
              <SidebarNavLink icon={BriefcaseBusiness} to="/recruiter/jobs">
                Job Postings
              </SidebarNavLink>
              <SidebarNavLink icon={Bot} to="/recruiter/ai">
                AI Copilot
              </SidebarNavLink>
              <SidebarNavLink
                disabled
                icon={Mail}
                title="Coming soon (Aswin)"
                to="/recruiter/messages"
              >
                Messages
              </SidebarNavLink>
              <SidebarNavLink icon={Users} to="/recruiter/connections">
                Connections
              </SidebarNavLink>
            </nav>
          </div>

          <div className="flex items-center gap-3">
            <Link
              aria-label="Open recruiter profile"
              className="flex items-center gap-3 rounded-md px-1 py-1 hover:bg-linkedin-background"
              to="/recruiter/profile"
            >
              <MemberAvatar name={recruiterName} size="sm" />
              <div className="hidden text-right sm:block">
                <p className="text-sm font-bold text-linkedin-text">{recruiterName}</p>
                <p className="text-xs font-semibold text-linkedin-muted">{companyLabel}</p>
              </div>
            </Link>
            <button className="linkedin-ghost" onClick={logout} type="button">
              <LogOut className="h-5 w-5" />
              <span className="max-md:hidden">Sign out</span>
            </button>
          </div>
        </div>
      </header>

      <div className="mx-auto grid w-full max-w-7xl grid-cols-[280px_minmax(0,1fr)] gap-6 px-4 py-6 max-lg:grid-cols-1">
        <aside className="grid h-fit gap-4">
          <Link
            aria-label="Open recruiter profile"
            className="linkedin-card block p-5 transition hover:shadow-sm"
            to="/recruiter/profile"
          >
            <div className="flex items-center gap-3">
              <MemberAvatar name={recruiterName} size="md" />
              <div className="min-w-0">
                <p className="truncate text-base font-bold text-linkedin-text">{recruiterName}</p>
                <p className="truncate text-sm font-semibold text-linkedin-muted">{companyLabel}</p>
              </div>
            </div>
            <p className="mt-3 text-xs font-semibold text-linkedin-muted">
              Recruiter profile card
            </p>
          </Link>

          <section className="linkedin-card p-5">
            <div className="flex items-start gap-3">
              <contextCard.icon className="mt-0.5 h-5 w-5 shrink-0 text-linkedin-blue" />
              <div>
                <h2 className="text-base font-bold text-linkedin-text">{contextCard.title}</h2>
                <p className="mt-1 text-sm font-semibold text-linkedin-muted">
                  {contextCard.text}
                </p>
              </div>
            </div>
          </section>
        </aside>

        <main className="min-w-0">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
