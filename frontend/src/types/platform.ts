export type Role = "member" | "recruiter";

export interface Session {
  role: Role;
  token: string;
  id: string;
  displayName: string;
  email: string;
  profile?: MemberProfile | null;
}

export interface MemberProfile {
  member_id: string;
  first_name: string;
  last_name: string;
  email: string;
  phone?: string | null;
  location?: string | null;
  headline?: string | null;
  about?: string | null;
  experience?: Array<Record<string, unknown>> | null;
  education?: Array<Record<string, unknown>> | null;
  skills?: string[] | null;
  profile_photo_url?: string | null;
  resume_text?: string | null;
  connections_count: number;
  profile_views: number;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface Job {
  job_id: string;
  company_id?: string | null;
  company_name?: string | null;
  recruiter_id: string;
  title: string;
  description: string;
  seniority_level?: string | null;
  employment_type: string;
  location: string;
  work_mode?: string | null;
  industry?: string | null;
  skills_required?: string[] | null;
  status: string;
  salary_min?: number | null;
  salary_max?: number | null;
  salary_currency: string;
  views_count: number;
  applicants_count: number;
  posted_at?: string | null;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface ApplicationRecord {
  application_id: string;
  job_id: string;
  member_id: string;
  status: string;
  resume_ref?: string | null;
  resume_text?: string | null;
  cover_letter?: string | null;
  answers?: Record<string, unknown> | null;
  application_datetime?: string | null;
  updated_at?: string | null;
}

export interface PaginatedApplications {
  items: ApplicationRecord[];
  page: number;
  page_size: number;
  total: number;
}

export interface MemberDashboard {
  member_id: string;
  profile_views_last_30_days: number;
  application_status_breakdown: Array<{ status: string; count: number }>;
}

export interface RecruiterDashboard {
  recruiter_id: string;
  window_days: number;
  top_jobs_by_applications: Array<{
    job_id: string;
    title: string;
    applications: number;
  }>;
  low_traction_jobs: Array<{
    job_id: string;
    title: string;
    applications: number;
  }>;
  city_distribution: Array<{
    city: string;
    state: string;
    applications: number;
  }>;
  clicks_per_job: Array<{
    job_id: string;
    title: string;
    clicks: number;
  }>;
  saves_per_day: Array<{
    date: string;
    saves: number;
  }>;
}

export interface Funnel {
  job_id: string;
  window_days: number;
  views: number;
  saves: number;
  applications: number;
  pipeline_healthy?: boolean;
  view_to_save_pct?: number | null;
  save_to_apply_pct?: number | null;
  view_to_apply_pct?: number | null;
}

export interface GeoDistributionPoint {
  city: string;
  state: string;
  applications: number;
}

export interface AiTaskSummary {
  task_id: string;
  status: string;
  trace_id: string;
}

export interface AiTaskStatus {
  task_id: string;
  trace_id: string;
  status: string;
  current_step?: string | null;
  step_results: Array<{
    step?: string;
    result?: unknown;
    timestamp?: string | null;
  }>;
}

export interface AiTaskResult {
  task_id: string;
  status: string;
  shortlist: Array<Record<string, unknown>>;
  outreach_draft?: string | null;
}

export interface AiTaskListItem {
  task_id: string;
  task_type: string;
  job_id: string;
  status: string;
  current_step?: string | null;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface Thread {
  thread_id: string;
  participant_ids: string[];
}

export interface Message {
  message_id: string;
  thread_id: string;
  sender_id: string;
  receiver_id: string;
  text: string;
  timestamp: string;
}

export interface Connection {
  connection_id: string;
  member_a_id: string;
  member_b_id: string;
  created_at: string;
  updated_at: string;
}

export interface ConnectionRequest {
  request_id: string;
  requester_id: string;
  receiver_id: string;
  status: string;
  message?: string | null;
  created_at: string;
  updated_at: string;
}
