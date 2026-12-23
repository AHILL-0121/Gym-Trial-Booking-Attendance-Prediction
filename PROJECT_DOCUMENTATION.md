# Project Documentation — Gym Trial Booking & Attendance Prediction

**Organization:** BUILSTRY Services — Student Empowerment Technical Simulation  
**Problem Statement:** No. 18  
**Project Name:** APEX PULSE — Gym Trial Booking & Attendance Prediction  
**Execution Mode:** 100% Local (SQLite WAL fallback, zero paid APIs, no GitHub/cloud deployment)

---

## 1. Problem Statement
Fitness centers offering free trial classes often suffer from overbooking, uncoordinated waitlists, manual attendance tracking, high trial no-show rates, inconsistent reminder follow-ups, and missed conversion opportunities due to unanalyzed post-trial feedback.

## 2. Proposed Solution
A complete, local-first full-stack web platform combining:
- Transaction-safe trial booking with strict overbooking prevention and 2-hour modification cutoffs
- FIFO waitlisting with 30-minute held offers and automatic expiration/cascade
- Role-based dashboards for **Visitor**, **Front Desk**, **Trainer**, and **Manager**
- APScheduler background automation for reminders, no-show sweeps, and waitlist expiration
- Internal **Message Outbox** approval workflow (no external SMS/WhatsApp delivery)
- Six locally executable **AI/ML & NLP** modules with honest out-of-time evaluation
- Interactive **Recharts** analytics powered by real database aggregates

## 3. System Architecture
```text
Browser (Next.js 15 + React 19 + TypeScript + Tailwind CSS v4 + Recharts)
        │  REST/JSON + HttpOnly JWT Cookie (apex_access_token)
        ▼
FastAPI Backend (Python 3.13 + Pydantic v2 + SQLAlchemy 2.0 + APScheduler)
        │  ├── Services: booking, attendance, outbox, jobs, audit
        │  ├── AI/ML: chatbot, enquiry_extractor, no_show_model,
        │  │          followup_generator, feedback_classifier
        ▼
SQLite WAL Database (gym_trial.db)  [PostgreSQL 16 compatible via DATABASE_URL]
```

## 4. Database Design (17 Relational Tables)
1. `roles` — `visitor`, `front_desk`, `trainer`, `manager`
2. `users` — Argon2id password hashes, active flag, `last_login_at`, role FK
3. `trainers` — linked to `users`, specialization, bio, phone
4. `trial_classes` — Strength Training, Cardio, Yoga, Zumba, Functional Training
5. `weekly_schedule_templates` — recurring weekly slots with trainer conflict checks
6. `class_schedules` — dated slots with `CheckConstraint(booked_count <= max_capacity)`
7. `bookings` — unique `booking_code`, mobile index, lead time, status, outcome
8. `booking_history` — immutable state-transition log
9. `waitlists` — FIFO queue positions, 30-min `offered_at` / `offer_expires_at`
10. `attendance_records` — unique per booking, check-in & mark timestamps
11. `message_outbox` — unique `dedupe_key`, statuses (`pending_review`, `approved`, `sent`, `rejected`, `skipped_opt_out`)
12. `active_offers` — manager-approved offers with validity dates
13. `follow_up_records` — outcomes, reasons, notes, next follow-up dates, AI category
14. `holiday_closures` — closure dates cancelling affected bookings automatically
15. `ai_predictions` — risk score, tier, reasons, suggested opening lines
16. `enquiry_records` — raw EN/TA/Tanglish text and extracted structured fields
17. `audit_logs` — login/logout, RBAC denials, attendance, outbox, scheduler, ML events

## 5. API Structure
- **Health:** `GET /api/v1/health`, `GET /api/v1/health/db`
- **Auth & RBAC:** `GET /auth/meta`, `POST /auth/login`, `POST /auth/logout`, `GET /auth/me`, `GET /auth/audit-logs`
- **Public Booking & Waitlist:** `GET /classes`, `GET /slots`, `POST /bookings`, `GET /bookings/{code}`, `POST /bookings/{code}/reschedule`, `POST /bookings/{code}/cancel`, `POST /waitlist/join`, `POST /waitlist/accept`, `POST /waitlist/expire-check`
- **Attendance, Outbox & Jobs:** `POST /attendance/check-in`, `POST /attendance/mark`, `GET /attendance/today`, `GET /attendance/overview`, `GET/PATCH /outbox`, `POST /outbox/{id}/approve|reject|mark-sent`, `GET /jobs/status`, `POST /jobs/{name}/run`
- **Manager Ops & Follow-Ups:** `GET/POST/PATCH/DELETE /manager/timetable`, `GET/PATCH /manager/classes`, `GET/POST/PATCH /manager/trainers`, `GET/POST/DELETE /manager/holidays`, `GET/POST/PATCH /manager/offers`, `GET/POST/PATCH /followups`, `POST /followups/{id}/prepare-message`
- **AI/ML (6 Modules):** `POST /ai/chat`, `POST /ai/chat/reset`, `POST /ai/enquiries/extract`, `POST /ai/no-show/train`, `GET /ai/no-show/metrics`, `GET /ai/priority-calls`, `POST /ai/priority-calls/{code}/log-call`, `POST /ai/followups/{id}/generate-draft`, `GET /ai/feedback/analysis`, `POST /ai/feedback/classify`, `PATCH /ai/feedback/{id}/correct`
- **Analytics:** `GET /analytics/overview` (filters: `date_from`, `date_to`, `class_slug`)

## 6. User Roles
- **Visitor (no login):** Browse classes/slots, book, receive `APX-XXXXXX` code, lookup, reschedule/cancel (2-hr cutoff), join/accept 30-min waitlist offers, use EN/TA/Tanglish chatbot.
- **Front Desk:** Search bookings, check in by code, manage Message Outbox approvals, call high-risk priority visitors, record outcomes & follow-ups.
- **Trainer:** Strictly isolated to assigned classes & rosters; mark Present / No-show.
- **Manager:** Timetable, classes, trainers, holidays, offers, background jobs, audit logs, AI Insights, and interactive Recharts analytics.

## 7. AI/ML Implementation & Honest Evaluation

### Feature 3 — No-Show Risk Prediction (`logreg_chrono_v1`)
- **Split:** Strict chronological split — **Months 1–4 train**, **Months 5–6 test** (zero data leakage; `prior_no_shows` counted strictly from earlier completed bookings).
- **Features:** `lead_time_days`, `start_hour`, `day_of_week`, `is_weekend`, `opt_in_reminders`, `prior_no_shows`, `prior_bookings`, `class_name`, `age_group`, `booking_source`.

| Model / Rule | Recall | Precision | F1 Score | ROC-AUC |
| --- | --- | --- | --- | --- |
| **LogisticRegression (ML)** | **76.85%** | **38.74%** | **0.5151** | **0.7048** |
| Baseline (`lead_time_days > 5`) | 31.2% | 42.4% | 0.3593 | N/A |

- **Interpretation:** Captures **76.85%** of actual no-shows (exceeding the ≥60% recall target) and beats the baseline F1 by **+0.1558**. Precision is **38.74%** (reported honestly — slightly below 40% due to class imbalance and cold-start visitors).

### Feature 2 — Enquiry Extraction (40 Held-Out EN/TA/Tanglish Enquiries)
- Achieved ≥80% accuracy on both `class_type` and `preferred_day`.

### Feature 6 — Feedback Classification (50 Labelled Notes)
- Achieved ≥38/50 correct classifications across `price`, `timing`, `distance`, `crowding`, and `trainer`.

## 8. Known Limitations
1. Trained on synthetic 6-month history; real-world performance requires monthly retraining.
2. External factors (weather, sudden traffic, personal emergencies) are unobserved at booking time.
3. Cold-start visitors (`prior_no_shows=0`) rely primarily on lead time, slot timing, and reminder opt-in.
4. No external SMS/WhatsApp provider is integrated (by design: internal preparation, approval, and manual sent logging only).
5. Running locally with SQLite WAL fallback; switching to PostgreSQL 16 requires installing Postgres/Docker and updating `DATABASE_URL`.

## 9. Future Improvements
- Optional PostgreSQL 16 deployment via `docker-compose.yml`
- Optional local LLM backend for open-ended Tamil/English chatbot phrasing
- Automated monthly model retraining job with drift alerts
- Playwright browser E2E suite for CI pipelines
