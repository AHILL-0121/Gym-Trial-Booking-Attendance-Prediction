export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "") || "http://localhost:8000";

export type UserRole = "visitor" | "front_desk" | "trainer" | "manager";

export interface ApiHealthResponse {
  status: string;
  service: string;
  version: string;
  environment: string;
  database_backend: string;
  timestamp: string;
}

export interface DatabaseHealthResponse {
  status: string;
  database_backend: string;
  latency_ms: number;
  tables_count: number;
  tables: string[];
  row_counts: Record<string, number>;
  checked_at: string;
}

export interface UserProfile {
  id: number;
  email: string;
  full_name: string;
  role: UserRole;
  is_active: boolean;
  trainer_id: number | null;
  last_login_at: string | null;
}

export interface LoginResponse {
  message: string;
  user: UserProfile;
  access_token: string;
  token_type: string;
  expires_in_minutes: number;
}

export interface DemoAccountInfo {
  role: UserRole;
  email: string;
  full_name: string;
  note: string;
}

export interface AuthMetaResponse {
  roles: string[];
  cookie_name: string;
  demo_accounts: DemoAccountInfo[];
}

export interface FrontDeskDashboardResponse {
  kpis: {
    today_bookings: number;
    tomorrow_bookings: number;
    waitlist_active: number;
    pending_outbox_messages: number;
    open_thinking_followups: number;
    total_enquiries: number;
  };
  upcoming_bookings: {
    id: number;
    booking_code: string;
    visitor_name: string;
    mobile_number: string;
    class_name: string;
    trainer_name: string;
    session_date: string;
    start_time: string;
    status: string;
    opt_in_reminders: boolean;
  }[];
}

export interface TrainerDashboardResponse {
  scoped_trainer: {
    id: number;
    full_name: string;
    specialization: string;
  } | null;
  kpis: {
    total_assigned_bookings: number;
    attended_count: number;
    no_show_count: number;
    show_up_rate_pct: number;
    upcoming_sessions_shown: number;
  };
  upcoming_classes: {
    schedule_id: number;
    class_name: string;
    trainer_name: string;
    session_date: string;
    start_time: string;
    end_time: string;
    booked_count: number;
    max_capacity: number;
    status: string;
    visitors: {
      booking_code: string;
      visitor_name: string;
      fitness_goal: string;
      status: string;
    }[];
  }[];
}

export interface ManagerDashboardResponse {
  kpis: {
    total_bookings: number;
    attended_count: number;
    no_show_count: number;
    cancelled_count: number;
    joined_count: number;
    show_up_rate_pct: number;
    conversion_rate_pct: number;
    enquiries_count: number;
    follow_up_notes_count: number;
    holiday_closures_count: number;
    active_offers_count: number;
    trainers_count: number;
  };
  class_breakdown: {
    class_name: string;
    total: number;
    attended: number;
    no_show: number;
    joined: number;
    show_up_rate_pct: number;
  }[];
  active_offers: {
    id: number;
    title: string;
    discount_text: string;
    valid_until: string;
    is_active: boolean;
  }[];
  recent_audit_logs: {
    id: number;
    action: string;
    actor_role: string;
    entity_type: string;
    entity_id: string | null;
    created_at: string;
  }[];
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    credentials: "include",
    cache: "no-store",
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers || {}),
    },
  });

  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const data = await response.json();
      if (data && typeof data.detail === "string") {
        detail = data.detail;
      }
    } catch {
      // ignore non-JSON body
    }
    throw new ApiError(response.status, detail);
  }
  return (await response.json()) as T;
}

export async function fetchApiHealth(signal?: AbortSignal): Promise<ApiHealthResponse> {
  return requestJson<ApiHealthResponse>("/api/v1/health", { signal });
}

export async function fetchDatabaseHealth(signal?: AbortSignal): Promise<DatabaseHealthResponse> {
  return requestJson<DatabaseHealthResponse>("/api/v1/health/db", { signal });
}

export async function fetchAuthMeta(): Promise<AuthMetaResponse> {
  return requestJson<AuthMetaResponse>("/api/v1/auth/meta");
}

export async function loginWithEmail(email: string, password: string): Promise<LoginResponse> {
  return requestJson<LoginResponse>("/api/v1/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
}

export async function logoutSession(): Promise<void> {
  await requestJson<{ message: string }>("/api/v1/auth/logout", { method: "POST" });
}

export async function fetchCurrentUser(): Promise<UserProfile> {
  return requestJson<UserProfile>("/api/v1/auth/me");
}

export async function fetchFrontDeskDashboard(): Promise<FrontDeskDashboardResponse> {
  return requestJson<FrontDeskDashboardResponse>("/api/v1/dashboard/front-desk");
}

export async function fetchTrainerDashboard(): Promise<TrainerDashboardResponse> {
  return requestJson<TrainerDashboardResponse>("/api/v1/dashboard/trainer");
}

export async function fetchManagerDashboard(): Promise<ManagerDashboardResponse> {
  return requestJson<ManagerDashboardResponse>("/api/v1/dashboard/manager");
}

export function roleHomePath(role: UserRole): string {
  switch (role) {
    case "manager":
      return "/dashboard/manager";
    case "front_desk":
      return "/dashboard/front-desk";
    case "trainer":
      return "/dashboard/trainer";
    default:
      return "/";
  }
}

export function formatRoleLabel(role: UserRole): string {
  switch (role) {
    case "front_desk":
      return "Front Desk";
    case "trainer":
      return "Trainer";
    case "manager":
      return "Manager";
    default:
      return "Visitor";
  }
}

// ---------------------------------------------------------------------------
// Phase 3: Public Booking & Waitlist API Types & Client Helpers
// ---------------------------------------------------------------------------

export interface TrialClassInfo {
  id: number;
  name: string;
  slug: string;
  description: string;
  default_duration_minutes: number;
  default_capacity: number;
  upcoming_slots: number;
}

export interface SlotSummary {
  id: number;
  trial_class_id: number;
  class_name: string;
  class_slug: string;
  class_description: string;
  trainer_id: number;
  trainer_name: string;
  trainer_specialization: string;
  session_date: string;
  start_time: string;
  end_time: string;
  max_capacity: number;
  booked_count: number;
  available_places: number;
  status: string;
  is_full: boolean;
  is_holiday: boolean;
  waitlist_count: number;
}

export interface BookingCreatePayload {
  schedule_id: number;
  visitor_name: string;
  mobile_number: string;
  age_group: string;
  fitness_goal: string;
  opt_in_reminders: boolean;
}

export interface BookingHistoryItem {
  id: number;
  from_status: string | null;
  to_status: string;
  note: string;
  created_at: string;
}

export interface WaitlistDetails {
  id: number;
  position: number;
  status: string;
  offered_at: string | null;
  offer_expires_at: string | null;
}

export interface BookingDetailResponse {
  id: number;
  booking_code: string;
  schedule_id: number;
  class_name: string;
  class_slug: string;
  trainer_name: string;
  session_date: string;
  start_time: string;
  end_time: string;
  visitor_name: string;
  mobile_number: string;
  age_group: string;
  fitness_goal: string;
  opt_in_reminders: boolean;
  status: string;
  booking_source: string;
  lead_time_days: number;
  booked_at: string;
  cancelled_at: string | null;
  cancellation_reason: string | null;
  can_modify: boolean;
  modify_cutoff_message: string;
  waitlist: WaitlistDetails | null;
  history: BookingHistoryItem[];
}

export interface MessageResult {
  message: string;
  booking: BookingDetailResponse;
}

export interface WaitlistJoinResponse {
  message: string;
  booking_code: string;
  waitlist_id: number;
  position: number;
  status: string;
  schedule_id: number;
  class_name: string;
  session_date: string;
  start_time: string;
}

export async function fetchTrialClasses(): Promise<TrialClassInfo[]> {
  return requestJson<TrialClassInfo[]>("/api/v1/classes");
}

export async function fetchSlots(params?: {
  class_slug?: string;
  days_ahead?: number;
}): Promise<SlotSummary[]> {
  const sp = new URLSearchParams();
  if (params?.class_slug) sp.set("class_slug", params.class_slug);
  if (params?.days_ahead) sp.set("days_ahead", String(params.days_ahead));
  const qs = sp.toString();
  return requestJson<SlotSummary[]>(`/api/v1/slots${qs ? `?${qs}` : ""}`);
}

export async function createBooking(payload: BookingCreatePayload): Promise<MessageResult> {
  return requestJson<MessageResult>("/api/v1/bookings", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function joinWaitlist(payload: BookingCreatePayload): Promise<WaitlistJoinResponse> {
  return requestJson<WaitlistJoinResponse>("/api/v1/waitlist/join", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function lookupBookingByCode(code: string): Promise<BookingDetailResponse> {
  return requestJson<BookingDetailResponse>(
    `/api/v1/bookings/${encodeURIComponent(code.trim().toUpperCase())}`
  );
}

export async function rescheduleBookingByCode(
  code: string,
  new_schedule_id: number
): Promise<MessageResult> {
  return requestJson<MessageResult>(
    `/api/v1/bookings/${encodeURIComponent(code.trim().toUpperCase())}/reschedule`,
    {
      method: "POST",
      body: JSON.stringify({ new_schedule_id }),
    }
  );
}

export async function cancelBookingByCode(
  code: string,
  reason?: string
): Promise<MessageResult> {
  return requestJson<MessageResult>(
    `/api/v1/bookings/${encodeURIComponent(code.trim().toUpperCase())}/cancel`,
    {
      method: "POST",
      body: JSON.stringify({ reason: reason || "Visitor requested cancellation" }),
    }
  );
}

export async function acceptWaitlistOffer(booking_code: string): Promise<MessageResult> {
  return requestJson<MessageResult>("/api/v1/waitlist/accept", {
    method: "POST",
    body: JSON.stringify({ booking_code: booking_code.trim().toUpperCase() }),
  });
}

// ---------------------------------------------------------------------------
// Phase 4: Attendance, Message Outbox & Background Jobs
// ---------------------------------------------------------------------------

export interface AttendanceTodayItem {
  id: number;
  booking_code: string;
  visitor_name: string;
  mobile_number: string;
  class_name: string;
  trainer_name: string;
  session_date: string;
  start_time: string;
  end_time: string;
  status: string;
  attendance_status: string | null;
  checked_in_at: string | null;
  opt_in_reminders: boolean;
}

export interface AttendanceTodayResponse {
  scope: string;
  pending_outbox_count: number;
  bookings: AttendanceTodayItem[];
}

export interface AttendanceOverviewResponse {
  attendance: {
    confirmed: number;
    checked_in: number;
    attended: number;
    no_show: number;
    cancelled: number;
    show_up_rate_pct: number;
    no_show_rate_pct: number;
    attendance_records_total: number;
  };
  messages: {
    pending_review: number;
    approved: number;
    sent: number;
    rejected: number;
    skipped_opt_out: number;
  };
}

export interface OutboxMessageItem {
  id: number;
  booking_id: number | null;
  booking_code: string | null;
  class_name: string | null;
  session_date: string | null;
  recipient_name: string;
  recipient_mobile: string;
  message_type: string;
  dedupe_key: string;
  draft_body: string;
  approved_body: string | null;
  status: string;
  scheduled_for: string | null;
  approved_at: string | null;
  logged_sent_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface OutboxListResponse {
  stats: {
    pending_review: number;
    approved: number;
    sent: number;
    rejected: number;
    skipped_opt_out: number;
  };
  messages: OutboxMessageItem[];
}

export interface BackgroundJobState {
  name: string;
  label: string;
  schedule: string;
  description: string;
  run_count: number;
  last_run_at: string | null;
  last_status: string;
  last_result: Record<string, number> | null;
  last_error: string | null;
}

export interface JobsStatusResponse {
  scheduler_enabled: boolean;
  scheduler_running: boolean;
  jobs: BackgroundJobState[];
}

export async function fetchAttendanceToday(params?: {
  q?: string;
  scope?: "today" | "upcoming";
}): Promise<AttendanceTodayResponse> {
  const sp = new URLSearchParams();
  if (params?.q) sp.set("q", params.q);
  if (params?.scope) sp.set("scope", params.scope);
  const qs = sp.toString();
  return requestJson<AttendanceTodayResponse>(`/api/v1/attendance/today${qs ? `?${qs}` : ""}`);
}

export async function checkInVisitorByCode(booking_code: string, notes = ""): Promise<{
  message: string;
  booking_code: string;
  booking_status: string;
  attendance_status: string;
}> {
  return requestJson("/api/v1/attendance/check-in", {
    method: "POST",
    body: JSON.stringify({ booking_code: booking_code.trim().toUpperCase(), notes }),
  });
}

export async function markVisitorAttendance(
  booking_code: string,
  status: "attended" | "no_show",
  notes = ""
): Promise<{
  message: string;
  booking_code: string;
  booking_status: string;
  attendance_status: string;
}> {
  return requestJson("/api/v1/attendance/mark", {
    method: "POST",
    body: JSON.stringify({ booking_code: booking_code.trim().toUpperCase(), status, notes }),
  });
}

export async function fetchAttendanceOverview(): Promise<AttendanceOverviewResponse> {
  return requestJson<AttendanceOverviewResponse>("/api/v1/attendance/overview");
}

export async function fetchOutboxMessages(params?: {
  status?: string;
  message_type?: string;
  q?: string;
}): Promise<OutboxListResponse> {
  const sp = new URLSearchParams();
  if (params?.status) sp.set("status", params.status);
  if (params?.message_type) sp.set("message_type", params.message_type);
  if (params?.q) sp.set("q", params.q);
  const qs = sp.toString();
  return requestJson<OutboxListResponse>(`/api/v1/outbox${qs ? `?${qs}` : ""}`);
}

export async function editOutboxMessage(id: number, body: string): Promise<void> {
  await requestJson(`/api/v1/outbox/${id}`, {
    method: "PATCH",
    body: JSON.stringify({ body }),
  });
}

export async function approveOutboxMessage(id: number, approved_body?: string): Promise<void> {
  await requestJson(`/api/v1/outbox/${id}/approve`, {
    method: "POST",
    body: JSON.stringify(approved_body ? { approved_body } : {}),
  });
}

export async function rejectOutboxMessage(id: number, reason?: string): Promise<void> {
  await requestJson(`/api/v1/outbox/${id}/reject`, {
    method: "POST",
    body: JSON.stringify({ reason: reason || "Rejected during staff review" }),
  });
}

export async function markOutboxMessageSent(id: number): Promise<void> {
  await requestJson(`/api/v1/outbox/${id}/mark-sent`, {
    method: "POST",
  });
}

export async function fetchJobsStatus(): Promise<JobsStatusResponse> {
  return requestJson<JobsStatusResponse>("/api/v1/jobs/status");
}

export async function runBackgroundJobNow(jobName: string): Promise<{
  message: string;
  job: BackgroundJobState;
}> {
  return requestJson(`/api/v1/jobs/${encodeURIComponent(jobName)}/run`, {
    method: "POST",
  });
}

// ---------------------------------------------------------------------------
// Phase 5: Post-Trial Follow-Ups & Manager Operations
// ---------------------------------------------------------------------------

export interface TimetableTemplateItem {
  id: number;
  trial_class_id: number;
  class_name: string;
  trainer_id: number;
  trainer_name: string;
  day_of_week: number;
  day_name: string;
  start_time: string;
  end_time: string;
  max_capacity: number;
  is_active: boolean;
}

export interface ManagerClassItem {
  id: number;
  name: string;
  slug: string;
  description: string;
  default_duration_minutes: number;
  default_capacity: number;
  is_active: boolean;
}

export interface ManagerTrainerItem {
  id: number;
  full_name: string;
  specialization: string;
  bio: string;
  phone: string | null;
  is_active: boolean;
}

export interface HolidayItem {
  id: number;
  closure_date: string;
  title: string;
  reason: string;
  affected_bookings_count: number;
  created_at?: string;
  schedules_closed?: number;
  messages_prepared?: number;
}

export interface OfferItem {
  id: number;
  title: string;
  description: string;
  discount_text: string;
  valid_from: string;
  valid_until: string;
  is_active: boolean;
  is_currently_valid: boolean;
  is_expired: boolean;
}

export interface FollowUpItem {
  id: number;
  booking_id: number;
  booking_code: string;
  visitor_name: string;
  mobile_number: string;
  fitness_goal: string;
  opt_in_reminders: boolean;
  class_name: string;
  session_date: string;
  outcome: "joined" | "thinking" | "not_interested";
  not_interested_reason: string | null;
  notes: string;
  next_follow_up_date: string | null;
  offer_id: number | null;
  offer_title: string | null;
  offer_discount_text: string | null;
  offer_is_valid: boolean | null;
  ai_draft_message: string | null;
  ai_reason_category: string | null;
  created_at: string;
  updated_at: string;
}

export interface OutcomeCandidateItem {
  booking_code: string;
  visitor_name: string;
  mobile_number: string;
  class_name: string;
  session_date: string;
  fitness_goal: string;
  outcome: string | null;
  outcome_reason: string | null;
}

export async function fetchManagerTimetable(): Promise<TimetableTemplateItem[]> {
  return requestJson<TimetableTemplateItem[]>("/api/v1/manager/timetable");
}

export async function createManagerTimetable(payload: {
  trial_class_id: number;
  trainer_id: number;
  day_of_week: number;
  start_time: string;
  end_time: string;
  max_capacity: number;
}): Promise<TimetableTemplateItem> {
  return requestJson<TimetableTemplateItem>("/api/v1/manager/timetable", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateManagerTimetable(
  id: number,
  payload: Partial<{
    trainer_id: number;
    day_of_week: number;
    start_time: string;
    end_time: string;
    max_capacity: number;
    is_active: boolean;
  }>
): Promise<TimetableTemplateItem> {
  return requestJson<TimetableTemplateItem>(`/api/v1/manager/timetable/${id}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function deleteManagerTimetable(id: number): Promise<void> {
  await requestJson(`/api/v1/manager/timetable/${id}`, { method: "DELETE" });
}

export async function fetchManagerClasses(): Promise<ManagerClassItem[]> {
  return requestJson<ManagerClassItem[]>("/api/v1/manager/classes");
}

export async function updateManagerClass(
  id: number,
  payload: Partial<{
    description: string;
    default_duration_minutes: number;
    default_capacity: number;
    is_active: boolean;
  }>
): Promise<ManagerClassItem> {
  return requestJson<ManagerClassItem>(`/api/v1/manager/classes/${id}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function fetchManagerTrainers(): Promise<ManagerTrainerItem[]> {
  return requestJson<ManagerTrainerItem[]>("/api/v1/manager/trainers");
}

export async function createManagerTrainer(payload: {
  full_name: string;
  specialization: string;
  bio: string;
  phone?: string;
}): Promise<ManagerTrainerItem> {
  return requestJson<ManagerTrainerItem>("/api/v1/manager/trainers", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateManagerTrainer(
  id: number,
  payload: Partial<{ full_name: string; specialization: string; bio: string; is_active: boolean }>
): Promise<ManagerTrainerItem> {
  return requestJson<ManagerTrainerItem>(`/api/v1/manager/trainers/${id}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function fetchManagerHolidays(): Promise<HolidayItem[]> {
  return requestJson<HolidayItem[]>("/api/v1/manager/holidays");
}

export async function declareManagerHoliday(payload: {
  closure_date: string;
  title: string;
  reason: string;
}): Promise<HolidayItem> {
  return requestJson<HolidayItem>("/api/v1/manager/holidays", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function deleteManagerHoliday(id: number): Promise<void> {
  await requestJson(`/api/v1/manager/holidays/${id}`, { method: "DELETE" });
}

export async function fetchOffers(onlyValid = false): Promise<OfferItem[]> {
  return requestJson<OfferItem[]>(`/api/v1/manager/offers${onlyValid ? "?only_valid=true" : ""}`);
}

export async function createOffer(payload: {
  title: string;
  description: string;
  discount_text: string;
  valid_from: string;
  valid_until: string;
  is_active: boolean;
}): Promise<OfferItem> {
  return requestJson<OfferItem>("/api/v1/manager/offers", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateOffer(
  id: number,
  payload: Partial<{
    title: string;
    description: string;
    discount_text: string;
    valid_from: string;
    valid_until: string;
    is_active: boolean;
  }>
): Promise<OfferItem> {
  return requestJson<OfferItem>(`/api/v1/manager/offers/${id}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function fetchFollowUps(params?: {
  outcome?: string;
  class_slug?: string;
  follow_up_date?: string;
  q?: string;
}): Promise<FollowUpItem[]> {
  const sp = new URLSearchParams();
  if (params?.outcome) sp.set("outcome", params.outcome);
  if (params?.class_slug) sp.set("class_slug", params.class_slug);
  if (params?.follow_up_date) sp.set("follow_up_date", params.follow_up_date);
  if (params?.q) sp.set("q", params.q);
  const qs = sp.toString();
  return requestJson<FollowUpItem[]>(`/api/v1/followups${qs ? `?${qs}` : ""}`);
}

export async function fetchOutcomeCandidates(q?: string): Promise<OutcomeCandidateItem[]> {
  const sp = new URLSearchParams();
  if (q) sp.set("q", q);
  const qs = sp.toString();
  return requestJson<OutcomeCandidateItem[]>(`/api/v1/followups/candidates${qs ? `?${qs}` : ""}`);
}

export async function createFollowUp(payload: {
  booking_code: string;
  outcome: "joined" | "thinking" | "not_interested";
  not_interested_reason?: string;
  notes: string;
  next_follow_up_date?: string;
  offer_id?: number;
}): Promise<FollowUpItem> {
  return requestJson<FollowUpItem>("/api/v1/followups", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateFollowUp(
  id: number,
  payload: Partial<{
    outcome: "joined" | "thinking" | "not_interested";
    not_interested_reason: string;
    notes: string;
    next_follow_up_date: string;
    offer_id: number;
  }>
): Promise<FollowUpItem> {
  return requestJson<FollowUpItem>(`/api/v1/followups/${id}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function prepareFollowUpMessage(
  id: number,
  payload?: { custom_body?: string; offer_id?: number }
): Promise<{ message: string; outbox_id: number; outbox_status: string; draft_body: string }> {
  return requestJson(`/api/v1/followups/${id}/prepare-message`, {
    method: "POST",
    body: JSON.stringify(payload || {}),
  });
}

// ---------------------------------------------------------------------------
// Phase 6: AI/ML Intelligence (All 6 Features)
// ---------------------------------------------------------------------------

export interface ChatResponse {
  session_id: string;
  stage: string;
  language: string;
  reply: string;
  booking_code?: string;
  slots: {
    id: number;
    class_name: string;
    trainer_name: string;
    session_date: string;
    start_time: string;
    end_time: string;
    available_places: number;
    is_full: boolean;
  }[];
}

export interface EnquiryExtractResponse {
  enquiry_id: number;
  extracted: {
    raw_text: string;
    detected_language: string;
    class_type: string | null;
    party_size: number;
    preferred_day: string | null;
    preferred_time: string | null;
    fitness_goal: string | null;
  };
  suggested_slots: {
    id: number;
    class_name: string;
    trainer_name: string;
    session_date: string;
    start_time: string;
    end_time: string;
    available_places: number;
  }[];
}

export interface NoShowMetricsReport {
  model_version: string;
  trained_at: string;
  split_strategy: string;
  train_period: { start: string; end: string; rows: number; no_show_rate_pct: number };
  test_period: { start: string; end: string; rows: number; no_show_rate_pct: number };
  thresholds: { high_risk: number; medium_risk: number };
  ml_model_metrics: {
    precision: number;
    recall: number;
    f1: number;
    roc_auc: number | null;
    true_positives: number;
    false_positives: number;
    true_negatives: number;
    false_negatives: number;
    predicted_high_count: number;
    actual_no_shows: number;
  };
  baseline_rule: {
    description: string;
    metrics: { precision: number; recall: number; f1: number };
  };
  acceptance_checks: {
    high_risk_recall_target_60pct: boolean;
    high_risk_precision_target_40pct: boolean;
    beats_baseline_f1: boolean;
  };
  limitations: string[];
}

export interface PriorityCallItem {
  booking_id: number;
  booking_code: string;
  visitor_name: string;
  mobile_number: string;
  class_name: string;
  session_date: string;
  start_time: string;
  lead_time_days: number;
  risk_score: number;
  risk_level: "high" | "medium" | "low";
  top_reasons: string[];
  suggested_opening_line: string;
  last_call: { result: string; notes: string; logged_at: string } | null;
}

export interface PriorityCallsResponse {
  window: string;
  risk_distribution: { high: number; medium: number; low: number };
  high_risk_count: number;
  items: PriorityCallItem[];
}

export interface FeedbackAnalysisResponse {
  total_notes_analyzed: number;
  category_counts: Record<string, number>;
  top_reasons: { category: string; count: number }[];
  monthly_trends: Array<Record<string, string | number>>;
  representative_examples: Record<string, { followup_id: number; note: string }[]>;
}

export async function sendChatMessage(session_id: string, message: string): Promise<ChatResponse> {
  return requestJson<ChatResponse>("/api/v1/ai/chat", {
    method: "POST",
    body: JSON.stringify({ session_id, message }),
  });
}

export async function resetChatSession(session_id: string): Promise<void> {
  await requestJson("/api/v1/ai/chat/reset", {
    method: "POST",
    body: JSON.stringify({ session_id }),
  });
}

export async function extractEnquiryText(raw_text: string): Promise<EnquiryExtractResponse> {
  return requestJson<EnquiryExtractResponse>("/api/v1/ai/enquiries/extract", {
    method: "POST",
    body: JSON.stringify({ raw_text }),
  });
}

export async function fetchNoShowMetrics(): Promise<NoShowMetricsReport> {
  return requestJson<NoShowMetricsReport>("/api/v1/ai/no-show/metrics");
}

export async function trainNoShowModel(): Promise<NoShowMetricsReport> {
  return requestJson<NoShowMetricsReport>("/api/v1/ai/no-show/train", { method: "POST" });
}

export async function fetchPriorityCalls(): Promise<PriorityCallsResponse> {
  return requestJson<PriorityCallsResponse>("/api/v1/ai/priority-calls");
}

export async function logPriorityCall(
  booking_code: string,
  result: string,
  notes = ""
): Promise<void> {
  await requestJson(`/api/v1/ai/priority-calls/${encodeURIComponent(booking_code)}/log-call`, {
    method: "POST",
    body: JSON.stringify({ result, notes }),
  });
}

export async function fetchFeedbackAnalysis(): Promise<FeedbackAnalysisResponse> {
  return requestJson<FeedbackAnalysisResponse>("/api/v1/ai/feedback/analysis");
}

export async function correctFeedbackCategory(
  followup_id: number,
  category: string
): Promise<void> {
  await requestJson(`/api/v1/ai/feedback/${followup_id}/correct`, {
    method: "PATCH",
    body: JSON.stringify({ category }),
  });
}

// ---------------------------------------------------------------------------
// Phase 7: Interactive Analytics (Recharts)
// ---------------------------------------------------------------------------

export interface AnalyticsOverviewResponse {
  filters: {
    date_from: string | null;
    date_to: string | null;
    class_slug: string | null;
  };
  available_classes: { name: string; slug: string }[];
  summary: {
    total_bookings: number;
    attended: number;
    no_shows: number;
    cancelled: number;
    joined: number;
    show_up_rate_pct: number;
    conversion_rate_pct: number;
    waitlist_total: number;
  };
  bookings_by_month: { month: string; total: number; attended: number; no_show: number; cancelled: number }[];
  attendance_vs_no_show: { name: string; value: number }[];
  show_up_by_class: { class_name: string; total: number; attended: number; no_show: number; show_up_rate_pct: number }[];
  conversion_by_class: { class_name: string; attended: number; joined: number; conversion_rate_pct: number }[];
  bookings_by_weekday: { weekday: string; total: number; attended: number; no_show: number; show_up_rate_pct: number }[];
  bookings_by_time_of_day: { bucket: string; total: number; show_up_rate_pct: number }[];
  lead_time_analysis: { bucket: string; total: number; attended: number; no_show: number; show_up_rate_pct: number }[];
  waitlist_demand: { class_name: string; total: number; waiting: number; offered: number; accepted: number; expired: number }[];
  monthly_follow_up_outcomes: { month: string; joined: number; thinking: number; not_interested: number }[];
  not_joining_reasons: { reason: string; count: number }[];
}

export async function fetchAnalyticsOverview(params?: {
  date_from?: string;
  date_to?: string;
  class_slug?: string;
}): Promise<AnalyticsOverviewResponse> {
  const sp = new URLSearchParams();
  if (params?.date_from) sp.set("date_from", params.date_from);
  if (params?.date_to) sp.set("date_to", params.date_to);
  if (params?.class_slug) sp.set("class_slug", params.class_slug);
  const qs = sp.toString();
  return requestJson<AnalyticsOverviewResponse>(`/api/v1/analytics/overview${qs ? `?${qs}` : ""}`);
}
