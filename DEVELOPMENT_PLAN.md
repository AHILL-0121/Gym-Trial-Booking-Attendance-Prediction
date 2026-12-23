# Development Plan — Gym Trial Booking & Attendance Prediction

**Project:** BUILSTRY Services — Student Empowerment Technical Simulation, Problem Statement No. 18  
**Architecture:** Local Monorepo (`frontend/` Next.js + `backend/` FastAPI + PostgreSQL/SQLite fallback)

---

## Phase 1: Foundation & Infrastructure *(Current)*
- [x] Inspect local runtime environment (Node.js v24.15.0, npm 11.12.1, Python 3.13.7, Git 2.53.0)
- [x] Note PostgreSQL/Docker availability and configure dual PostgreSQL + local SQLite fallback
- [x] Create clean monorepo directory structure (`frontend/`, `backend/`, `docker-compose.yml`)
- [x] Configure environment variables (`.env.example`, `backend/.env.example`, `frontend/.env.example`)
- [x] Design complete 17-table relational schema using SQLAlchemy 2.0 (portable PostgreSQL & SQLite)
- [x] Set up Alembic migrations and generate `0001_initial_schema`
- [x] Implement FastAPI app with `/api/v1/health` and `/api/v1/health/db` endpoints + CORS + security headers
- [x] Set up Next.js (App Router, TypeScript, Tailwind CSS) with premium dark theme & electric blue accents
- [x] Connect frontend to backend live health & schema diagnostics
- [x] Verify both servers run and communicate cleanly; run initial Pytest check

## Phase 2: Authentication, RBAC & Seed Data *(Complete)*
- [x] Argon2 password hashing (`argon2-cffi`) and JWT authentication with HttpOnly cookies + Bearer fallback
- [x] Role-Based Access Control dependencies (`visitor`, `front_desk`, `trainer`, `manager`)
- [x] Seed roles, demo accounts (Manager, Front Desk, 5 Trainers), 5 trial class types, weekly schedule templates
- [x] Synthetic data generator: 6 months of history, 3,646 trial bookings, attendance, outcomes, 220 free-text enquiries, 220 post-trial follow-up notes
- [x] Audit logging service for security-critical and state-changing actions
- [x] Login UI & protected dashboard route guards (`/login`, `/dashboard/front-desk`, `/dashboard/trainer`, `/dashboard/manager`)

## Phase 3: Core Booking Engine & Waitlist System *(Complete)*
- [x] Public slots API (available dates, time slots, remaining capacity, holiday exclusions)
- [x] Transactional booking creation with overbooking prevention (`SELECT FOR UPDATE` on PostgreSQL / `RLock` + `BEGIN IMMEDIATE` + atomic conditional `UPDATE` on SQLite)
- [x] Unique booking code generation & single active upcoming trial per mobile number rule
- [x] Booking lookup, reschedule & cancel enforcing the 2-hour cutoff rule
- [x] Waitlist join, FIFO promotion queue, 30-minute hold expiration & automatic release
- [x] Booking history trail & automatic `message_outbox` confirmation/waitlist drafts (deduped & opt-out safe)
- [x] Public visitor booking portal & `/manage-booking` lookup/reschedule/cancel/accept-offer UI

## Phase 4: Attendance, Scheduler & Message Outbox *(Complete)*
- [x] Front desk check-in by booking code & trainer attendance marking (Present / No-show, scoped to assigned classes only)
- [x] Automatic `no_show` marking after class end time via APScheduler (plus midnight-wrap safety)
- [x] APScheduler background jobs: day-before reminders, 3-hour reminders, auto no-show, waitlist expiry, daily priority prep
- [x] Message Outbox statuses (`pending_review`, `approved`, `sent`, `rejected`, `skipped_opt_out`) with unique `dedupe_key` and opt-out protection
- [x] Front desk message review, inline edit, approve, reject, and manual mark-as-sent workflow (no external SMS/WhatsApp delivery)
- [x] Upgraded Front Desk, Message Outbox, Trainer, and Manager UIs with live job triggers & status monitoring

## Phase 5: Post-Trial Follow-Up & Manager Operations *(Complete)*
- [x] Record trial outcomes (`joined`, `thinking`, `not_interested` + required reason), notes, follow-up dates, and outcome history
- [x] Manager CRUD for weekly timetable templates (with trainer conflict checks), trial classes, trainers, holidays (auto-cancel + outbox drafts), and offers (active/expired enforcement)
- [x] Dedicated `/dashboard/followups` and `/dashboard/manager/operations` interfaces integrated with existing dark glassmorphic `DashboardShell`
- [x] Follow-up message draft preparation queued to Message Outbox (never auto-sent)

## Phase 6: AI/ML Features (All 6 Integrated with Real Data) *(Complete)*
- [x] **Feature 1 — Bilingual Chat Booking (English + Tamil + Tanglish):** intent/slot extraction, live availability lookup, name/mobile collection, summary & explicit confirmation, lookup/cancel by code
- [x] **Feature 2 — Free-Text Enquiry Extraction:** class type, party size, preferred day/time, fitness goal + matched live available slots (tested on 40 held-out enquiries, ≥80% class & day accuracy)
- [x] **Feature 3 — No-Show Prediction ML Model:** Pandas/Scikit-learn pipeline trained on months 1–4, evaluated on months 5–6 vs baseline rule (`lead_time_days > 5`), zero data leakage, Recall `76.8%`, Precision `38.7%`, F1 `0.515` vs Baseline `0.359`, ROC-AUC `0.7048`, documented limitations
- [x] **Feature 4 — Priority Calling List:** today & tomorrow high-risk bookings with risk reasons, personalized opening lines, and call outcome logging
- [x] **Feature 5 — AI Follow-Up Message Generation:** personalized EN & TA drafts for `thinking` visitors referencing only active manager-approved offers (never expired/inactive)
- [x] **Feature 6 — Follow-Up Reason Analysis:** NLP categorization (`price`, `timing`, `distance`, `crowding`, `trainer`) with counts, monthly trends, anonymized examples, manual reclassification (≥38/50 accuracy target met)

## Phase 7: Analytics, Automated Testing & Final Verification *(Complete)*
- [x] Interactive Manager Analytics dashboard (`/dashboard/manager/analytics`) powered by Recharts & real SQL aggregates (all 10 charts + date & class filters)
- [x] Complete Pytest suite covering concurrency (20 simultaneous for last 3 spots), RBAC, waitlist expiry, attendance, reminders, ops, all 6 AI/ML features, and analytics
- [x] Complete `README.md`, `PROJECT_DOCUMENTATION.md`, and updated `DEVELOPMENT_PLAN.md`
- [x] Final production build (`npm run build`) and live end-to-end verification across both servers
