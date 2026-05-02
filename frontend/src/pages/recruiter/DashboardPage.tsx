import { useCallback, useEffect, useMemo, useState } from "react";
import { MetricTile } from "../../components/Charts";
import { EmptyState } from "../../components/EmptyState";
import { Feedback } from "../../components/Feedback";
import { useAuth } from "../../context/AuthContext";
import { useRecruiterJobs } from "../../hooks/recruiter/useRecruiterJobs";
import { ApiError, api } from "../../services/api";
import type { Funnel, GeoDistributionPoint, Job, RecruiterDashboard } from "../../types/platform";
import { formatNumber } from "../../utils/formatting";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

function describeError(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "Something went wrong.";
}

export function DashboardPage() {
  const { session } = useAuth();
  const { jobs, busy, error, setError } = useRecruiterJobs();
  const [selectedJobId, setSelectedJobId] = useState<string>("");
  const [funnel, setFunnel] = useState<Funnel | null>(null);
  const [dashboard, setDashboard] = useState<RecruiterDashboard | null>(null);
  const [geo, setGeo] = useState<GeoDistributionPoint[]>([]);

  const selectedJob = useMemo(
    () => jobs.find((job) => job.job_id === selectedJobId) ?? null,
    [jobs, selectedJobId],
  );

  const loadDashboard = useCallback(async () => {
    if (!session) return;
    try {
      const result = await api.recruiterDashboard(session.id, session.token);
      setDashboard(result);
    } catch {
      setDashboard(null);
    }
  }, [session]);

  const loadFunnel = useCallback(
    async (jobId: string) => {
      if (!session) return;
      try {
        const result = await api.funnel(jobId, session.token);
        setFunnel(result);
      } catch (funnelError) {
        setFunnel(null);
        setError(describeError(funnelError));
      }
    },
    [session, setError],
  );

  const loadGeo = useCallback(
    async (jobId: string) => {
      if (!session) return;
      try {
        const result = await api.analyticsGeo(jobId, session.token);
        setGeo(result);
      } catch (geoError) {
        setGeo([]);
        setError(describeError(geoError));
      }
    },
    [session, setError],
  );

  useEffect(() => {
    if (!selectedJobId && jobs.length > 0) {
      setSelectedJobId(jobs[0].job_id);
    }
    if (jobs.length === 0) {
      setSelectedJobId("");
      setFunnel(null);
    }
  }, [jobs, selectedJobId]);

  useEffect(() => {
    if (!selectedJobId) return;
    void loadFunnel(selectedJobId);
    void loadGeo(selectedJobId);
  }, [loadFunnel, loadGeo, selectedJobId]);

  useEffect(() => {
    void loadDashboard();
  }, [loadDashboard]);

  useEffect(() => {
    function refreshSelectedJobMetrics() {
      void loadDashboard();
      if (selectedJobId) {
        void loadFunnel(selectedJobId);
        void loadGeo(selectedJobId);
      }
    }

    function refreshIfVisible() {
      if (document.visibilityState === "visible") {
        refreshSelectedJobMetrics();
      }
    }

    document.addEventListener("visibilitychange", refreshIfVisible);
    window.addEventListener("focus", refreshSelectedJobMetrics);

    return () => {
      document.removeEventListener("visibilitychange", refreshIfVisible);
      window.removeEventListener("focus", refreshSelectedJobMetrics);
    };
  }, [loadDashboard, loadFunnel, loadGeo, selectedJobId]);

  const topJobsChartData = useMemo(
    () =>
      (dashboard?.top_jobs_by_applications ?? []).map((item) => ({
        name: item.title,
        value: item.applications,
      })),
    [dashboard],
  );
  const lowTractionChartData = useMemo(
    () =>
      (dashboard?.low_traction_jobs ?? []).map((item) => ({
        name: item.title,
        value: item.applications,
      })),
    [dashboard],
  );
  const clicksChartData = useMemo(
    () =>
      (dashboard?.clicks_per_job ?? []).map((item) => ({
        name: item.title,
        value: item.clicks,
      })),
    [dashboard],
  );
  const savesChartData = useMemo(
    () =>
      (dashboard?.saves_per_day ?? []).map((item) => ({
        date: item.date,
        saves: item.saves,
      })),
    [dashboard],
  );
  const geoChartData = useMemo(
    () =>
      geo.map((item) => ({
        name: item.state ? `${item.city}, ${item.state}` : item.city,
        value: item.applications,
      })),
    [geo],
  );

  const renderEmptyChart = () => <EmptyState>No data yet</EmptyState>;

  return (
    <div className="grid gap-6">
      <section className="grid grid-cols-3 gap-4 max-md:grid-cols-1">
        <MetricTile label="Posted jobs" value={formatNumber(jobs.length)} />
        <MetricTile
          label="Applicants"
          subtext={selectedJob?.title ?? "Select a job"}
          value={formatNumber(selectedJob?.applicants_count)}
        />
        <MetricTile
          label="View to apply"
          subtext="Selected job funnel"
          value={`${funnel?.view_to_apply_pct ?? 0}%`}
        />
      </section>

      <Feedback message={error} tone="error" />
      {busy ? (
        <p className="linkedin-card p-5 text-sm font-semibold text-linkedin-muted">
          Loading recruiter workspace...
        </p>
      ) : null}

      <section className="linkedin-card p-5">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="text-xs font-bold uppercase text-linkedin-blue">Recruiter Dashboard</p>
            <h1 className="text-2xl font-bold text-linkedin-text">Selected job funnel</h1>
          </div>
          <label className="text-sm font-semibold text-linkedin-muted">
            Job selector
            <select
              className="linkedin-input mt-1 min-w-72 max-w-full"
              onChange={(event) => {
                setError(null);
                setSelectedJobId(event.target.value);
              }}
              value={selectedJobId}
            >
              {jobs.length === 0 ? (
                <option value="">No jobs available</option>
              ) : (
                jobs.map((job: Job) => (
                  <option key={job.job_id} value={job.job_id}>
                    {job.title}
                  </option>
                ))
              )}
            </select>
          </label>
        </div>

        {funnel ? (
          <div className="grid grid-cols-3 gap-3 max-sm:grid-cols-1">
            <MetricTile label="Views (last 30 days)" value={formatNumber(funnel.views)} />
            <MetricTile label="Saves" value={formatNumber(funnel.saves)} />
            <MetricTile label="Applications" value={formatNumber(funnel.applications)} />
          </div>
        ) : (
          <EmptyState>Select a job to load funnel data.</EmptyState>
        )}
      </section>

      <section className="grid grid-cols-2 gap-6 max-xl:grid-cols-1">
        <article className="linkedin-card p-5">
          <h2 className="mb-4 text-lg font-bold text-linkedin-text">
            Top 10 jobs by applications (last 30 days)
          </h2>
          {topJobsChartData.length === 0 ? (
            renderEmptyChart()
          ) : (
            <div className="h-80">
              <ResponsiveContainer height="100%" width="100%">
                <BarChart data={topJobsChartData} layout="vertical">
                  <CartesianGrid stroke="#e5e7eb" strokeDasharray="3 3" />
                  <XAxis type="number" />
                  <YAxis dataKey="name" type="category" width={160} />
                  <Tooltip />
                  <Bar dataKey="value" fill="#0a66c2" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </article>

        <article className="linkedin-card p-5">
          <h2 className="mb-4 text-lg font-bold text-linkedin-text">
            Lowest-traction jobs (last 30 days)
          </h2>
          {lowTractionChartData.length === 0 ? (
            renderEmptyChart()
          ) : (
            <div className="h-80">
              <ResponsiveContainer height="100%" width="100%">
                <BarChart data={lowTractionChartData} layout="vertical">
                  <CartesianGrid stroke="#e5e7eb" strokeDasharray="3 3" />
                  <XAxis type="number" />
                  <YAxis dataKey="name" type="category" width={160} />
                  <Tooltip />
                  <Bar dataKey="value" fill="#2563eb" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </article>

        <article className="linkedin-card p-5">
          <h2 className="mb-4 text-lg font-bold text-linkedin-text">
            Clicks per job (last 30 days)
          </h2>
          {clicksChartData.length === 0 ? (
            renderEmptyChart()
          ) : (
            <div className="h-80">
              <ResponsiveContainer height="100%" width="100%">
                <BarChart data={clicksChartData} layout="vertical">
                  <CartesianGrid stroke="#e5e7eb" strokeDasharray="3 3" />
                  <XAxis type="number" />
                  <YAxis dataKey="name" type="category" width={160} />
                  <Tooltip />
                  <Bar dataKey="value" fill="#1d4ed8" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </article>

        <article className="linkedin-card p-5">
          <h2 className="mb-4 text-lg font-bold text-linkedin-text">
            Saved jobs per day (last 30 days)
          </h2>
          {savesChartData.length === 0 ? (
            renderEmptyChart()
          ) : (
            <div className="h-80">
              <ResponsiveContainer height="100%" width="100%">
                <LineChart data={savesChartData}>
                  <CartesianGrid stroke="#e5e7eb" strokeDasharray="3 3" />
                  <XAxis dataKey="date" />
                  <YAxis />
                  <Tooltip />
                  <Line dataKey="saves" stroke="#0a66c2" strokeWidth={2} type="monotone" />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
        </article>

        <article className="linkedin-card p-5 xl:col-span-2">
          <h2 className="mb-4 text-lg font-bold text-linkedin-text">
            Applications by city — last 30 days · {selectedJob?.title ?? "No job selected"}
          </h2>
          {geoChartData.length === 0 ? (
            renderEmptyChart()
          ) : (
            <div className="h-80">
              <ResponsiveContainer height="100%" width="100%">
                <BarChart data={geoChartData}>
                  <CartesianGrid stroke="#e5e7eb" strokeDasharray="3 3" />
                  <XAxis dataKey="name" />
                  <YAxis />
                  <Tooltip />
                  <Bar dataKey="value" fill="#0a66c2" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </article>
      </section>
    </div>
  );
}
