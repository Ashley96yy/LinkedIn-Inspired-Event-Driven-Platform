import { useCallback, useEffect, useState } from "react";
import { useAuth } from "../../context/AuthContext";
import { ApiError, api } from "../../services/api";
import type { Job } from "../../types/platform";

function describeError(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "Something went wrong.";
}

export function useRecruiterJobs() {
  const { session } = useAuth();
  const [jobs, setJobs] = useState<Job[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const loadJobs = useCallback(async () => {
    if (!session) return;
    setBusy(true);
    setError(null);
    try {
      const result = await api.jobsByRecruiter(session.id, session.token);
      setJobs(result);
    } catch (loadError) {
      setJobs([]);
      setError(describeError(loadError));
    } finally {
      setBusy(false);
    }
  }, [session]);

  const createJob = useCallback(
    async (payload: Parameters<typeof api.createJob>[0]) => {
      if (!session) return;
      setBusy(true);
      setError(null);
      setMessage(null);
      try {
        await api.createJob(payload, session.token);
        setMessage("Job posted successfully.");
        await loadJobs();
      } catch (createError) {
        setError(describeError(createError));
      } finally {
        setBusy(false);
      }
    },
    [loadJobs, session],
  );

  const closeJob = useCallback(
    async (jobId: string) => {
      if (!session) return;
      setBusy(true);
      setError(null);
      setMessage(null);
      try {
        await api.closeJob(jobId, session.token);
        setMessage("Job closed.");
        await loadJobs();
      } catch (closeError) {
        setError(describeError(closeError));
      } finally {
        setBusy(false);
      }
    },
    [loadJobs, session],
  );

  useEffect(() => {
    void loadJobs();
  }, [loadJobs]);

  useEffect(() => {
    function refreshIfVisible() {
      if (document.visibilityState === "visible") {
        void loadJobs();
      }
    }

    function refreshOnFocus() {
      void loadJobs();
    }

    document.addEventListener("visibilitychange", refreshIfVisible);
    window.addEventListener("focus", refreshOnFocus);

    return () => {
      document.removeEventListener("visibilitychange", refreshIfVisible);
      window.removeEventListener("focus", refreshOnFocus);
    };
  }, [loadJobs]);

  return {
    jobs,
    setJobs,
    busy,
    error,
    setError,
    message,
    setMessage,
    loadJobs,
    createJob,
    closeJob,
  };
}
