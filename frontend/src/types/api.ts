export interface User {
  id: number;
  full_name: string;
  email: string | null;
  enrollment_number: string | null;
  role: string;
  is_active: boolean;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
}

export interface Department {
  id: number;
  name: string;
  code: string;
  description: string | null;
  is_active: boolean;
}

export interface Course {
  id: number;
  department_id: number;
  code: string;
  title: string;
  credit_hours: number;
  course_type: string;
  is_active: boolean;
}

export interface Teacher {
  id: number;
  department_id: number;
  employee_code: string;
  designation: string | null;
  employment_type: string;
  max_weekly_hours: number;
  is_active: boolean;
}

export interface Room {
  id: number;
  room_code: string;
  building: string;
  floor: number | null;
  capacity: number;
  room_type: string;
  is_active: boolean;
}

export interface Section {
  id: number;
  program_id: number;
  name: string;
  batch_year: number;
  semester_number: number;
  student_strength: number;
  is_active: boolean;
}

export interface AcademicTerm {
  id: number;
  name: string;
  academic_year: string;
  semester_type: string;
  is_active: boolean;
}

export interface TimetableSummary {
  id: number;
  name: string;
  algorithm_name: string | null;
  version: number;
  hard_violations: number;
  soft_penalty: number;
  status: string;
  created_at: string;
  is_outdated: boolean;
}

export interface GridEntry {
  entry_id: number;
  offering_id: number;
  day: string;
  slot_number: number;
  start_time: string;
  end_time: string;
  course_code: string;
  course_title: string;
  session_type: string;
  section_name: string;
  teacher_name: string;
  room_code: string;
}

export interface TimetableGrid {
  timetable_id: number;
  name: string;
  algorithm: string | null;
  hard_violations: number;
  soft_penalty: number;
  entries: GridEntry[];
}

export interface GenerateResponse {
  timetable_id: number;
  name: string;
  algorithm: string;
  hard_violations: number;
  soft_penalty: number;
  entries_count: number;
  runtime_s: number;
}

export interface RescheduleResponse {
  timetable_id: number;
  removed: number;
  repaired: number;
  failed: number;
  penalty_before: number;
  penalty_after: number;
  runtime_s: number;
}

export interface CancellationRow {
  id: number;
  timetable_entry_id: number;
  course_code: string;
  course_title: string;
  section_name: string;
  day: string;
  slot_number: number;
  start_time: string;
  end_time: string;
  reason: string | null;
  scope: string;
  cancelled_at: string;
}

export interface CancelResponse {
  id: number;
  timetable_entry_id: number;
  cancelled_by_user_id: number;
  reason: string | null;
  scope: string;
  notified_students: number;
}

export interface NotificationRow {
  id: number;
  type: string;
  title: string;
  body: string | null;
  is_read: boolean;
  created_at: string;
}