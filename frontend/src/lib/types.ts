export type RoleName = "VISITOR" | "MANAGER" | "TRAINER";

export type BookingStatus = "PENDING" | "APPROVED" | "REJECTED" | "CANCELLED";

export type AttendanceStatus = "PRESENT" | "ABSENT";

export type NotificationType =
  | "BOOKING_SUBMITTED"
  | "BOOKING_APPROVED"
  | "BOOKING_REJECTED"
  | "BOOKING_CANCELLED";

export interface User {
  id: number;
  full_name: string;
  email: string;
  mobile: string;
  role: RoleName;
  is_active: boolean;
  trainer_id: number | null;
  created_at: string;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface GymClass {
  id: number;
  name: string;
  category: string;
  description: string;
  duration_minutes: number;
  intensity: string;
  image_url: string;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface TrainerSummary {
  id: number;
  user_id: number;
  full_name: string;
  specialty: string;
  bio: string;
  is_active: boolean;
}

export interface ClassSchedule {
  id: number;
  class_id: number;
  class_name: string;
  class_category: string;
  class_description: string;
  class_intensity: string;
  class_image_url: string;
  trainer_id: number;
  trainer_name: string;
  trainer_specialty: string;
  schedule_date: string;
  start_time: string;
  end_time: string;
  room: string;
  capacity: number;
  reserved_count: number;
  available_spots: number;
  is_active: boolean;
  is_past: boolean;
}

export interface BookingHistoryItem {
  from_status: string | null;
  to_status: string;
  note: string | null;
  created_at: string;
}

export interface Booking {
  id: number;
  booking_code: string;
  status: BookingStatus;
  schedule_id: number;
  class_name: string;
  class_category: string;
  trainer_name: string;
  schedule_date: string;
  start_time: string;
  end_time: string;
  room: string;
  requested_at: string;
  decided_at: string | null;
  decision_note: string | null;
  cancelled_at: string | null;
  cancellation_reason: string | null;
  attendance_status: AttendanceStatus | null;
  history: BookingHistoryItem[];
}

export interface ManagerBooking extends Booking {
  visitor_id: number;
  visitor_name: string;
  visitor_email: string;
  visitor_mobile: string;
  decided_by_name: string | null;
}

export interface PublicBookingStatus {
  booking_code: string;
  class_name: string;
  booking_date: string;
  booking_time: string;
  status: BookingStatus;
  status_message: string;
}

export interface ManagerOverview {
  total_bookings: number;
  pending_bookings: number;
  approved_bookings: number;
  rejected_bookings: number;
  cancelled_bookings: number;
  upcoming_classes: number;
  total_present: number;
  total_absent: number;
  active_classes: number;
  active_trainers: number;
}

export interface TrainerRosterItem {
  booking_id: number;
  booking_code: string;
  visitor_name: string;
  booking_status: BookingStatus;
  attendance_status: AttendanceStatus | null;
  attendance_note: string | null;
  marked_at: string | null;
  marked_by_name: string | null;
}

export interface TrainerScheduleDetail {
  schedule: ClassSchedule;
  roster: TrainerRosterItem[];
  present_count: number;
  absent_count: number;
  unmarked_count: number;
}

export interface AttendanceSummaryRow {
  schedule_id: number;
  class_name: string;
  trainer_name: string;
  schedule_date: string;
  start_time: string;
  end_time: string;
  approved_count: number;
  present_count: number;
  absent_count: number;
  unmarked_count: number;
}

export interface NotificationItem {
  id: number;
  booking_id: number | null;
  event_type: NotificationType;
  title: string;
  message: string;
  is_read: boolean;
  created_at: string;
}

export interface NotificationListResponse {
  unread_count: number;
  items: NotificationItem[];
}

export interface ChatbotResponse {
  available: boolean;
  provider: string;
  status: string;
  message: string;
}
