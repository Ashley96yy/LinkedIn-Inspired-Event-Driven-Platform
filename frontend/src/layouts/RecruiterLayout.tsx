import {
  Bot,
  BriefcaseBusiness,
  LayoutDashboard,
  LogOut,
  Mail,
  UserCircle,
} from "lucide-react";
import type { ComponentType, ReactNode } from "react";
import { NavLink, Outlet } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

function navClass({ isActive }: { isActive: boolean }) {
  return [
    "flex min-h-11 items-center gap-3 rounded-lg px-3 text-sm font-semibold transition",
    isActive
      ? "bg-linkedin-blue-light text-linkedin-blue"
      : "text-linkedin-muted hover:bg-linkedin-background hover:text-linkedin-text",
  ].join(" ");
}

function SidebarNavLink({
  to,
  icon: Icon,
  children,
  end = false,
}: {
  to: string;
  icon: ComponentType<{ className?: string }>;
  children: ReactNode;
  end?: boolean;
}) {
  return (
    <NavLink className={navClass} end={end} to={to}>
      <Icon className="h-4.5 w-4.5" />
      <span>{children}</span>
    </NavLink>
  );
}

export function RecruiterLayout() {
  const { session, logout } = useAuth();
  const recruiterName = session?.displayName || "Recruiter";
  const companyLabel =
    session?.email && session.email.includes("@")
      ? `${session.email.split("@")[1]}`
      : "Company";

  return (
    <div className="min-h-screen bg-linkedin-background">
      <div className="mx-auto grid w-full max-w-7xl grid-cols-[260px_minmax(0,1fr)] gap-6 px-4 py-6 max-lg:grid-cols-1">
        <aside className="linkedin-card flex h-full flex-col p-4 max-lg:sticky max-lg:top-4">
          <div className="border-b border-linkedin-border px-2 pb-4">
            <p className="text-lg font-bold text-linkedin-text">{recruiterName}</p>
            <p className="text-sm font-semibold text-linkedin-muted">{companyLabel}</p>
          </div>

          <nav className="mt-4 grid gap-1">
            <SidebarNavLink end icon={LayoutDashboard} to="/recruiter">
              Dashboard
            </SidebarNavLink>
            <SidebarNavLink icon={BriefcaseBusiness} to="/recruiter/jobs">
              Job Postings
            </SidebarNavLink>
            <button
              className="flex min-h-11 cursor-not-allowed items-center gap-3 rounded-lg px-3 text-left text-sm font-semibold text-linkedin-muted/70"
              title="AI task list coming soon"
              type="button"
            >
              <Bot className="h-4.5 w-4.5" />
              <span>AI Tasks</span>
            </button>
            <SidebarNavLink icon={UserCircle} to="/recruiter/profile">
              Profile
            </SidebarNavLink>
            <button
              className="flex min-h-11 cursor-not-allowed items-center gap-3 rounded-lg px-3 text-left text-sm font-semibold text-linkedin-muted/70"
              title="Coming soon (Aswin)"
              type="button"
            >
              <Mail className="h-4.5 w-4.5" />
              <span>Messages</span>
            </button>
          </nav>

          <button
            className="linkedin-ghost mt-auto w-full justify-start"
            onClick={logout}
            type="button"
          >
            <LogOut className="h-4 w-4" />
            Logout
          </button>
        </aside>

        <main className="min-w-0">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
