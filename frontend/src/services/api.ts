import type {
  AiTaskResult,
  AiTaskStatus,
  AiTaskSummary,
  ApplicationRecord,
  Funnel,
  Job,
  MemberDashboard,
  MemberProfile,
  PaginatedApplications,
  RecruiterDashboard,
} from "../types/platform";

type ServiceName = "profile" | "job" | "application" | "ai";

interface RequestOptions {
  token?: string;
  signal?: AbortSignal;
}

export class ApiError extends Error {
  status: number;
  detail: unknown;

  constructor(message: string, status: number, detail: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

const bases: Record<ServiceName, string> = {
  profile: import.meta.env.VITE_PROFILE_API_BASE ?? "/api/profile",
  job: import.meta.env.VITE_JOB_API_BASE ?? "/api/job",
  application: import.meta.env.VITE_APPLICATION_API_BASE ?? "/api/application",
  ai: import.meta.env.VITE_AI_API_BASE ?? "/api/ai",
};

function serviceUrl(service: ServiceName, path: string): string {
  return `${bases[service].replace(/\/$/, "")}${path}`;
}

function friendlyError(payload: unknown, fallback: string): string {
  if (payload && typeof payload === "object" && "detail" in payload) {
    const detail = (payload as { detail: unknown }).detail;
    if (typeof detail === "string") return detail;
    if (detail && typeof detail === "object" && "message" in detail) {
      const message = (detail as { message: unknown }).message;
      if (typeof message === "string") return message;
    }
  }
  return fallback;
}

async function post<T>(
  service: ServiceName,
  path: string,
  body: Record<string, unknown>,
  options: RequestOptions = {},
): Promise<T> {
  const headers: HeadersInit = { "Content-Type": "application/json" };
  if (options.token) headers.Authorization = `Bearer ${options.token}`;

  let response: Response;
  try {
    response = await fetch(serviceUrl(service, path), {
      method: "POST",
      headers,
      body: JSON.stringify(body),
      signal: options.signal,
    });
  } catch (error) {
    const message =
      error instanceof Error
        ? error.message
        : "Could not reach the backend service.";
    throw new ApiError(message, 0, error);
  }

  const text = await response.text();
  const payload = text ? JSON.parse(text) : null;

  if (!response.ok) {
    throw new ApiError(
      friendlyError(payload, `${response.status} ${response.statusText}`),
      response.status,
      payload,
    );
  }

  return payload as T;
}

export const api = {
  createMember(payload: {
    first_name: string;
    last_name: string;
    email: string;
    password: string;
    location?: string;
    headline?: string;
    skills?: string[];
    resume_text?: string;
  }) {
    return post<MemberProfile>("profile", "/members/create", payload);
  },

  memberLogin(email: string, password: string) {
    return post<{ access_token: string; token_type: string; member_id: string }>(
      "profile",
      "/members/login",
      { email, password },
    );
  },

  recruiterLogin(email: string, password: string) {
    return post<{
      access_token: string;
      token_type: string;
      recruiter_id: string;
    }>("job", "/recruiters/login", { email, password });
  },

  getMember(memberId: string, token: string) {
    return post<MemberProfile>(
      "profile",
      "/members/get",
      { member_id: memberId },
      { token },
    );
  },

  memberDashboard(memberId: string, token: string) {
    return post<MemberDashboard>(
      "profile",
      "/analytics/member/dashboard",
      { member_id: memberId },
      { token },
    );
  },

  searchJobs(payload: {
    keyword?: string;
    location?: string;
    employment_type?: string;
    industry?: string;
    work_mode?: string;
    seniority_level?: string;
    limit?: number;
    offset?: number;
  }) {
    return post<Job[]>("job", "/jobs/search", payload);
  },

  getJob(jobId: string, token?: string) {
    return post<Job>("job", "/jobs/get", { job_id: jobId }, { token });
  },

  saveJob(jobId: string, token: string) {
    return post<{ message: string; job_id: string }>(
      "job",
      "/jobs/save",
      { job_id: jobId },
      { token },
    );
  },

  jobsByRecruiter(recruiterId: string, token: string, limit = 50) {
    return post<Job[]>(
      "job",
      "/jobs/byRecruiter",
      { recruiter_id: recruiterId, limit, offset: 0 },
      { token },
    );
  },

  recruiterDashboard(recruiterId: string, token: string, windowDays = 30) {
    return post<RecruiterDashboard>(
      "job",
      "/analytics/recruiter/dashboard",
      { recruiter_id: recruiterId, window_days: windowDays },
      { token },
    );
  },

  funnel(jobId: string, token: string, windowDays = 30) {
    return post<Funnel>(
      "job",
      "/analytics/funnel",
      { job_id: jobId, window_days: windowDays },
      { token },
    );
  },

  submitApplication(payload: {
    job_id: string;
    member_id: string;
    resume_ref?: string;
    resume_text?: string;
    cover_letter?: string;
    answers?: Record<string, unknown>;
    idempotency_key?: string;
  }) {
    return post<{ application_id: string; status: string }>(
      "application",
      "/applications/submit",
      payload,
    );
  },

  applicationsByMember(memberId: string, page = 1, pageSize = 20) {
    return post<PaginatedApplications>("application", "/applications/byMember", {
      member_id: memberId,
      page,
      page_size: pageSize,
    });
  },

  applicationsByJob(jobId: string, page = 1, pageSize = 100) {
    return post<PaginatedApplications>("application", "/applications/byJob", {
      job_id: jobId,
      page,
      page_size: pageSize,
    });
  },

  updateApplicationStatus(
    applicationId: string,
    status: string,
    recruiterId: string,
    reason?: string,
  ) {
    return post<{
      application_id: string;
      old_status: string;
      new_status: string;
      updated: boolean;
    }>("application", "/applications/updateStatus", {
      application_id: applicationId,
      status,
      updated_by: recruiterId,
      reason,
    });
  },

  addApplicationNote(applicationId: string, recruiterId: string, note: string) {
    return post<{ application_id: string; note_added: boolean }>(
      "application",
      "/applications/addNote",
      { application_id: applicationId, recruiter_id: recruiterId, note },
    );
  },

  submitAiTask(jobId: string, recruiterId: string) {
    return post<AiTaskSummary>("ai", "/ai/tasks/submit", {
      job_id: jobId,
      recruiter_id: recruiterId,
      task_type: "candidate_shortlist_outreach",
      constraints: {
        top_n: 5,
        require_human_approval: true,
      },
    });
  },

  aiStatus(taskId: string) {
    return post<AiTaskStatus>("ai", "/ai/tasks/status", { task_id: taskId });
  },

  aiResult(taskId: string) {
    return post<AiTaskResult>("ai", "/ai/tasks/result", { task_id: taskId });
  },

  approveAiTask(
    taskId: string,
    reviewerId: string,
    decision: "approved" | "rejected",
    editedOutput?: string,
  ) {
    return post<{ task_id: string; status: string; approval_state: string }>(
      "ai",
      "/ai/tasks/approve",
      {
        task_id: taskId,
        reviewer_id: reviewerId,
        decision,
        edited_output: editedOutput || undefined,
      },
    );
  },
};

export function createIdempotencyKey(prefix: string): string {
  if ("crypto" in window && "randomUUID" in window.crypto) {
    return `${prefix}-${window.crypto.randomUUID()}`;
  }
  return `${prefix}-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}
