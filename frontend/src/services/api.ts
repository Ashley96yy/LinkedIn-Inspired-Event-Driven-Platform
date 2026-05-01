import type {
  AiTaskListItem,
  AiTaskResult,
  AiTaskStatus,
  AiTaskSummary,
  ApplicationRecord,
  Connection,
  ConnectionRequest,
  Funnel,
  GeoDistributionPoint,
  Job,
  MemberDashboard,
  MemberProfile,
  Message,
  PaginatedApplications,
  RecruiterDashboard,
  Thread,
} from "../types/platform";

type ServiceName = "profile" | "job" | "application" | "message" | "ai";

interface RequestOptions {
  token?: string;
  memberId?: string;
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
  message: import.meta.env.VITE_MESSAGE_API_BASE ?? "/api/message",
  ai: import.meta.env.VITE_AI_API_BASE ?? "/api/ai",
};

let currentSessionMemberId: string | null = null;
let onUnauthorized: (() => void) | null = null;

export function setApiSessionMemberId(memberId: string | null) {
  currentSessionMemberId = memberId;
}

export function setApiUnauthorizedHandler(handler: (() => void) | null) {
  onUnauthorized = handler;
}

function serviceUrl(service: ServiceName, path: string): string {
  return `${bases[service].replace(/\/$/, "")}${path}`;
}

function headers(
  service: ServiceName,
  options: RequestOptions = {},
  hasBody = true,
): HeadersInit {
  const next: HeadersInit = {};
  const messageMemberId =
    service === "message" ? options.memberId ?? currentSessionMemberId : undefined;

  if (hasBody) next["Content-Type"] = "application/json";
  if (options.token) next.Authorization = `Bearer ${options.token}`;
  if (messageMemberId) next["X-Member-Id"] = messageMemberId;
  return next;
}

function detailMessage(payload: unknown): string | null {
  if (!payload || typeof payload !== "object" || !("detail" in payload)) return null;
  const detail = (payload as { detail: unknown }).detail;
  if (typeof detail === "string") return detail;
  if (detail && typeof detail === "object" && "message" in detail) {
    const message = (detail as { message: unknown }).message;
    if (typeof message === "string") return message;
  }
  if (Array.isArray(detail)) {
    return detail
      .map((item) => {
        if (item && typeof item === "object" && "msg" in item) {
          return String((item as { msg: unknown }).msg);
        }
        return String(item);
      })
      .join(", ");
  }
  return null;
}

function friendlyError(payload: unknown, status: number, fallback: string): string {
  const raw = detailMessage(payload) ?? fallback;
  const lower = raw.toLowerCase();

  if ((status === 400 || status === 409) && lower.includes("already exists")) {
    return "An account with this email already exists.";
  }
  if ((status === 400 || status === 409) && lower.includes("duplicate application")) {
    return "You have already applied to this job.";
  }
  if ((status === 400 || status === 409) && lower.includes("closed job")) {
    return "This job is closed and is no longer accepting applications.";
  }
  if (status === 401) {
    if (lower.includes("token") || lower.includes("expire")) {
      return "Your session has expired. Please sign in again.";
    }
    return raw || "Please sign in to continue.";
  }
  if (status === 403) {
    return "Your session is not authorized for that action.";
  }
  if (status === 502 || status === 503 || status === 504) {
    return "This service is temporarily unavailable. Please try again in a moment.";
  }

  return raw;
}

async function parsePayload(response: Response): Promise<unknown> {
  const text = await response.text();
  if (!text) return null;
  try {
    return JSON.parse(text);
  } catch {
    return text;
  }
}

async function request<T>(
  service: ServiceName,
  path: string,
  init: RequestInit,
  options: RequestOptions = {},
  _retried = false,
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(serviceUrl(service, path), {
      ...init,
      headers: {
        ...headers(service, options, init.body != null),
        ...(init.headers ?? {}),
      },
      signal: options.signal,
    });
  } catch (error) {
    const message =
      error instanceof Error
        ? error.message
        : "Could not reach the backend service.";
    throw new ApiError(message, 0, error);
  }

  if (!_retried && (response.status === 502 || response.status === 503 || response.status === 504)) {
    await new Promise((resolve) => setTimeout(resolve, 500));
    return request<T>(service, path, init, options, true);
  }

  const payload = await parsePayload(response);

  if (!response.ok) {
    if (response.status === 401 && options.token && onUnauthorized) {
      onUnauthorized();
    }
    throw new ApiError(
      friendlyError(payload, response.status, `${response.status} ${response.statusText}`),
      response.status,
      payload,
    );
  }

  return payload as T;
}

function post<T>(
  service: ServiceName,
  path: string,
  body: Record<string, unknown>,
  options: RequestOptions = {},
): Promise<T> {
  return request<T>(
    service,
    path,
    {
      method: "POST",
      body: JSON.stringify(body),
    },
    options,
  );
}

function get<T>(
  service: ServiceName,
  path: string,
  options: RequestOptions = {},
): Promise<T> {
  return request<T>(
    service,
    path,
    {
      method: "GET",
    },
    options,
  );
}

function put<T>(
  service: ServiceName,
  path: string,
  body: Record<string, unknown>,
  options: RequestOptions = {},
): Promise<T> {
  return request<T>(
    service,
    path,
    {
      method: "PUT",
      body: JSON.stringify(body),
    },
    options,
  );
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

  createRecruiter(payload: {
    first_name: string;
    last_name: string;
    email: string;
    password: string;
    company_name: string;
    phone?: string;
    company_website?: string;
    company_industry?: string;
    company_size?: string;
  }) {
    return post<{
      access_token: string;
      token_type: string;
      recruiter_id: string;
    }>("job", "/recruiters/create", payload);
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

  searchMembers(
    payload: {
      skill?: string;
      location?: string;
      keyword?: string;
      limit?: number;
      offset?: number;
    },
    token: string,
  ) {
    return post<MemberProfile[]>("profile", "/members/search", payload, { token });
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

  getJob(jobId: string, token: string) {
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

  analyticsGeo(jobId: string, token: string, windowDays = 30) {
    return post<GeoDistributionPoint[]>(
      "job",
      "/analytics/geo",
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
  }, token: string) {
    return post<{ application_id: string; status: string }>(
      "application",
      "/applications/submit",
      payload,
      { token },
    );
  },

  applicationsByMember(memberId: string, token = "", page = 1, pageSize = 20) {
    return post<PaginatedApplications>(
      "application",
      "/applications/byMember",
      {
        member_id: memberId,
        page,
        page_size: pageSize,
      },
      { token },
    );
  },

  applicationsByJob(jobId: string, token = "", page = 1, pageSize = 100) {
    return post<PaginatedApplications>(
      "application",
      "/applications/byJob",
      {
        job_id: jobId,
        page,
        page_size: pageSize,
      },
      { token },
    );
  },

  updateApplicationStatus(
    applicationId: string,
    status: string,
    recruiterId: string,
    token: string,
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
    }, { token });
  },

  submitAiTask(jobId: string, recruiterId: string, token: string) {
    return post<AiTaskSummary>("ai", "/tasks/submit", {
      job_id: jobId,
      recruiter_id: recruiterId,
      task_type: "candidate_shortlist_outreach",
      constraints: {
        top_n: 5,
        require_human_approval: true,
      },
    }, { token });
  },

  aiStatus(taskId: string, token: string) {
    return post<AiTaskStatus>("ai", "/tasks/status", { task_id: taskId }, { token });
  },

  aiResult(taskId: string, token: string) {
    return post<AiTaskResult>("ai", "/tasks/result", { task_id: taskId }, { token });
  },

  approveAiTask(
    taskId: string,
    reviewerId: string,
    decision: "approved" | "rejected",
    token: string,
    editedOutput?: string,
  ) {
    return post<{ task_id: string; status: string; approval_state: string }>(
      "ai",
      "/tasks/approve",
      {
        task_id: taskId,
        reviewer_id: reviewerId,
        decision,
        edited_output: editedOutput || undefined,
      },
      { token },
    );
  },

  listAiTasks(recruiterId: string, token: string, limit = 50) {
    return post<AiTaskListItem[]>(
      "ai",
      "/tasks/byRecruiter",
      { recruiter_id: recruiterId, limit },
      { token },
    );
  },

  sendMessage(memberId: string, receiverId: string, text: string, token = "") {
    return post<Message>(
      "message",
      "/messages/",
      { receiver_id: receiverId, text },
      { memberId, token },
    );
  },

  messageThreads(memberId: string, token = "") {
    return get<Thread[]>("message", "/messages/threads", { memberId, token });
  },

  threadMessages(memberId: string, threadId: string, token = "") {
    return get<Message[]>("message", `/messages/threads/${threadId}`, { memberId, token });
  },

  connectionRequests(memberId: string, token = "") {
    return get<ConnectionRequest[]>("message", "/connections/requests", { memberId, token });
  },

  listConnections(memberId: string, token = "") {
    return get<Connection[]>("message", "/connections/", { memberId, token });
  },

  addApplicationNote(applicationId: string, recruiterId: string, note: string, token: string) {
    return post<{ application_id: string; note_added: boolean }>(
      "application",
      "/applications/addNote",
      { application_id: applicationId, recruiter_id: recruiterId, note },
      { token },
    );
  },

  createConnectionRequest(memberId: string, receiverId: string, token = "", message?: string) {
    return post<ConnectionRequest>(
      "message",
      "/connections/requests",
      { receiver_id: receiverId, message },
      { memberId, token },
    );
  },

  updateConnectionRequest(memberId: string, requestId: string, status: string, token = "") {
    return put<ConnectionRequest>(
      "message",
      `/connections/requests/${requestId}`,
      { status },
      { memberId, token },
    );
  },

  deleteMember(memberId: string, token: string) {
    return post<{ message: string; member_id: string }>(
      "profile",
      "/members/delete",
      { member_id: memberId },
      { token },
    );
  },

  updateMember(
    memberId: string,
    payload: Partial<{
      first_name: string;
      last_name: string;
      email: string;
      headline: string;
      about: string;
      location: string;
      skills: string[];
      phone: string;
      experience: Array<Record<string, unknown>>;
      education: Array<Record<string, unknown>>;
      profile_photo_url: string;
      resume_text: string;
    }>,
    token: string,
  ) {
    return post<MemberProfile>(
      "profile",
      "/members/update",
      { member_id: memberId, ...payload },
      { token },
    );
  },

  createJob(
    payload: {
      title: string;
      description: string;
      location: string;
      employment_type: string;
      work_mode?: string;
      industry?: string;
      skills_required?: string[];
      salary_min?: number;
      salary_max?: number;
      salary_currency?: string;
    },
    token: string,
  ) {
    return post<Job>("job", "/jobs/create", payload, { token });
  },

  updateJob(
    payload: {
      job_id: string;
      title?: string;
      description?: string;
      status?: string;
    },
    token: string,
  ) {
    return post<Job>("job", "/jobs/update", payload, { token });
  },

  closeJob(jobId: string, token: string) {
    return post<Job>(
      "job",
      "/jobs/close",
      { job_id: jobId },
      { token },
    );
  },

};

export function createIdempotencyKey(prefix: string): string {
  if ("crypto" in window && "randomUUID" in window.crypto) {
    return `${prefix}-${window.crypto.randomUUID()}`;
  }
  return `${prefix}-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

export function aiProgressUrl(taskId: string): string {
  const configured = import.meta.env.VITE_AI_WS_BASE ?? bases.ai;
  const base = new URL(configured, window.location.origin);
  base.protocol = base.protocol === "https:" ? "wss:" : "ws:";
  const normalizedPath = base.pathname.replace(/\/$/, "");
  const wsBase = normalizedPath.endsWith("/ws")
    ? normalizedPath
    : `${normalizedPath}/ws`;
  base.pathname = `${wsBase}/${taskId}`;
  base.search = "";
  return base.toString();
}
