import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import {
  AppLayout,
  ProtectedRoute,
  PublicLayout,
  PublicOnlyRoute,
} from "./components/Layout";
import { AuthProvider } from "./context/AuthContext";
import { RecruiterLayout } from "./layouts/RecruiterLayout";
import { ApplicationsPage } from "./pages/ApplicationsPage";
import { AiTaskPage } from "./pages/AiTaskPage";
import {
  LoginPage,
  RecruiterLoginPage,
  RecruiterSignupPage,
  SignupPage,
} from "./pages/AuthPages";
import { JobsPage } from "./pages/JobsPage";
import { LandingPage } from "./pages/LandingPage";
import { MemberHomePage } from "./pages/MemberHomePage";
import { MessagesPage } from "./pages/MessagesPage";
import { NetworkPage } from "./pages/NetworkPage";
import { ProfilePage } from "./pages/ProfilePage";
import { ApplicantsPage } from "./pages/recruiter/ApplicantsPage";
import { AiTasksPage } from "./pages/recruiter/AiTasksPage";
import { ConnectionsPage } from "./pages/recruiter/ConnectionsPage";
import { DashboardPage } from "./pages/recruiter/DashboardPage";
import { JobPostingsPage } from "./pages/recruiter/JobPostingsPage";
import { ProfilePage as RecruiterProfilePage } from "./pages/recruiter/ProfilePage";

function NotFoundPage() {
  return (
    <main className="grid min-h-[calc(100vh-76px)] place-items-center px-4">
      <section className="linkedin-card max-w-md p-7 text-center">
        <h1 className="text-3xl font-bold text-linkedin-text">Page not found</h1>
        <p className="mt-3 text-sm font-semibold text-linkedin-muted">
          The page you are looking for is unavailable.
        </p>
      </section>
    </main>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<PublicLayout />}>
            <Route index element={<LandingPage />} />
            <Route element={<PublicOnlyRoute />}>
              <Route path="login" element={<LoginPage />} />
              <Route path="signup" element={<SignupPage />} />
              <Route path="recruiter/login" element={<RecruiterLoginPage />} />
              <Route path="recruiter/signup" element={<RecruiterSignupPage />} />
            </Route>
          </Route>

          <Route element={<ProtectedRoute roles={["member"]} />}>
            <Route element={<AppLayout />}>
              <Route path="home" element={<MemberHomePage />} />
              <Route path="jobs" element={<JobsPage />} />
              <Route path="applications" element={<ApplicationsPage />} />
              <Route path="messages" element={<MessagesPage />} />
              <Route path="network" element={<NetworkPage />} />
              <Route path="profile" element={<ProfilePage />} />
            </Route>
          </Route>

          <Route element={<ProtectedRoute roles={["recruiter"]} />}>
            <Route element={<RecruiterLayout />}>
              <Route path="recruiter" element={<DashboardPage />} />
              <Route path="recruiter/jobs" element={<JobPostingsPage />} />
              <Route
                path="recruiter/jobs/:jobId/applicants"
                element={<ApplicantsPage />}
              />
              <Route path="recruiter/ai" element={<AiTasksPage />} />
              <Route path="recruiter/ai/:taskId" element={<AiTaskPage />} />
              <Route path="recruiter/profile" element={<RecruiterProfilePage />} />
              <Route path="recruiter/connections" element={<ConnectionsPage />} />
              <Route path="recruiter/dashboard" element={<Navigate replace to="/recruiter" />} />
            </Route>
          </Route>

          <Route path="not-found" element={<NotFoundPage />} />
          <Route path="*" element={<Navigate replace to="/not-found" />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}
