# PS 18: Gym Trial Booking & Attendance Prediction (APEX PULSE)

**Builstry Services Technical Simulation, Batch 01 (14–27 December 2026)**

## Team and Roles
- **Ragul K (FSD):** Frontend, backend, database design, and integration
- **Jeeva S (AI&ML):** AI/ML features and no-show prediction model

---

## Problem Summary
Gyms offering free trial classes often struggle with overbooking, uncoordinated waitlists, manual attendance tracking, high trial no-show rates, inconsistent reminder follow-ups, and missed conversion opportunities due to unanalyzed post-trial feedback.

**APEX PULSE** is a complete, locally executable full-stack gym trial management platform that enforces overbooking-safe bookings, automates FIFO waitlists with 30-minute held offers, tracks attendance, manages an internal message-outbox approval workflow, predicts trial no-shows using machine learning, and surfaces live operational analytics.

---

## Key Features

### Public Visitor Experience (`/`, `/manage-booking`)
- Browse 5 trial class types (**Strength Training**, **Cardio**, **Yoga**, **Zumba**, **Functional Training**) with live remaining capacity
- Concurrency-safe free trial booking (no account required; unique `APX-XXXXXX` booking code)
- One upcoming trial booking per 10-digit mobile number
- 2-hour cutoff enforcement for rescheduling and cancellation
- Full-slot FIFO waitlisting with 30-minute held offers and automatic expiry cascade
- **Bilingual AI Booking Chatbot** supporting **English, Tamil, and Tanglish** (explicit confirmation required before booking)

### Front Desk Dashboard (`/dashboard/front-desk`, `/dashboard/front-desk/outbox`, `/dashboard/followups`)
- Search bookings by booking code, mobile number, or visitor name
- Check in visitors by booking code
- Internal **Message Outbox** review queue (edit, approve, reject, manual mark-as-sent; opt-out protection & deduplication; **no external SMS/WhatsApp delivery**)
- Post-trial outcome recording (`Joined`, `Thinking`, `Not Interested` with required reason) and follow-up scheduling
- **Who To Call First** priority list for today & tomorrow's high-risk visitors

### Trainer Portal (`/dashboard/trainer`)
- Strictly isolated access to assigned classes and visitor rosters only
- Live **Present / No-show** attendance marking and summary metrics

### Manager Command Center (`/dashboard/manager`, `/dashboard/manager/operations`, `/dashboard/manager/analytics`)
- Weekly recurring timetable CRUD with trainer scheduling conflict checks
- Trial class & trainer management
- Holiday closure declaration (automatically cancels affected bookings, releases capacity, and queues cancellation drafts in Message Outbox)
- Active offer management (only currently active, non-expired offers can be used in follow-up drafts)
- APScheduler background job monitor with manual run controls (day-before reminders, 3-hour reminders, auto no-show sweep, waitlist expiry, daily priority prep)
- **AI Insights Dashboard** (`/dashboard/ai-insights`)
- **10 Interactive Recharts Analytics Charts** (`/dashboard/manager/analytics`) with date and class filters backed by real SQL aggregates

---

## Technology Stack

| Layer | Technologies |
| --- | --- |
| **Frontend** | Next.js 15 (App Router), React 19, TypeScript, Tailwind CSS v4, Recharts, Zod, Lucide Icons |
| **Backend** | Python 3.13, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, APScheduler |
| **Database** | **SQLite WAL (default local dev)** · PostgreSQL 16 compatible via `DATABASE_URL` & `docker-compose.yml` |
| **Auth & Security** | Argon2id password hashing, HttpOnly JWT cookies, RBAC (4 roles), Audit Logs |
| **AI / ML** | NumPy, Pandas, Scikit-learn, Joblib (**100% local — no paid API keys required**) |
| **Testing** | Pytest (`26` passing automated tests) |

---

## Architecture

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

---

## Folder Structure

```text
.
├── .github/
│   └── pull_request_template.md
├── ai/                           # Reserved repo folder (.gitkeep)
├── backend/
│   ├── alembic/                  # Database migrations (17-table schema)
│   ├── app/
│   │   ├── api/v1/               # REST API routers (health, auth, dashboard, bookings,
│   │   │                         # attendance, outbox, jobs, manager_ops, followups, ai, analytics)
│   │   ├── core/                 # Settings & Argon2id/JWT security
│   │   ├── db/                   # SQLAlchemy base, engine/session, synthetic seed script
│   │   ├── ml/                   # All 6 AI/ML & NLP modules + metrics JSON
│   │   ├── models/               # 17 ORM entities & domain enums
│   │   ├── schemas/              # Pydantic request/response schemas
│   │   ├── services/             # Booking engine, attendance, outbox, jobs, audit
│   │   └── tasks/                # APScheduler background runner
│   ├── tests/                    # 26 Pytest tests across all 7 phases
│   ├── alembic.ini
│   ├── pytest.ini
│   ├── requirements.txt
│   └── .env.example
├── docs/                         # Reserved repo folder (.gitkeep)
├── frontend/
│   ├── src/
│   │   ├── app/                  # Next.js App Router pages (15 built routes)
│   │   ├── components/           # Shared UI, chatbot, auth provider, booking portal
│   │   └── lib/                  # Typed API client & utilities
│   ├── package.json
│   ├── next.config.ts
│   └── .env.example
├── docker-compose.yml            # Optional PostgreSQL 16 container
├── .env.example
├── AI_USAGE.md
├── DEVELOPMENT_PLAN.md
├── PROJECT_DOCUMENTATION.md
└── README.md
```

---

## Local Setup & Installation

> **Database & API Key Note:** This project uses **local SQLite (`backend/gym_trial.db`) by default** — PostgreSQL and Docker are not required for local execution. All AI/ML features run locally with Python/Scikit-learn and **do not require any paid API keys**.

### 1. Backend Setup (FastAPI)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe -m app.db.seed
```

### 2. Frontend Setup (Next.js)

```powershell
cd frontend
npm install --legacy-peer-deps
Copy-Item .env.example .env.local
```

---

## Running the Application Locally

Open two terminals from the project root:

- **Backend (`http://localhost:8000`):**
  ```powershell
  cd backend
  .\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
  ```
  - Swagger UI: `http://localhost:8000/docs`
  - API Health: `http://localhost:8000/api/v1/health`
  - DB Health: `http://localhost:8000/api/v1/health/db`

- **Frontend (`http://localhost:3000`):**
  ```powershell
  cd frontend
  npm run dev
  ```

---

## Running Automated Tests & Production Build

```powershell
# Backend Pytest suite (26 tests)
cd backend
.\.venv\Scripts\pytest.exe -v

# Frontend production build (15 routes)
cd frontend
npm run build
```

---

## Demo Login Credentials (Local Development Only)

| Role | Email | Password |
| --- | --- | --- |
| Manager | `manager@apexpulse.local` | `Manager@123` |
| Front Desk | `frontdesk@apexpulse.local` | `FrontDesk@123` |
| Trainer (Strength) | `arjun.trainer@apexpulse.local` | `Trainer@123` |
| Trainer (Cardio) | `divya.trainer@apexpulse.local` | `Trainer@123` |
| Trainer (Yoga) | `meera.trainer@apexpulse.local` | `Trainer@123` |
| Trainer (Zumba) | `vikram.trainer@apexpulse.local` | `Trainer@123` |
| Trainer (Functional) | `sanjay.trainer@apexpulse.local` | `Trainer@123` |

*(Visitors booking a free trial do not need an account.)*

---

## AI/ML Evaluation Results (Actual, Honest Metrics)

### No-Show Risk Prediction (`LogisticRegression`, Chronological Split: Months 1–4 Train → Months 5–6 Test)

| Metric | ML Model (`logreg_chrono_v1`) | Baseline Rule (`lead_time_days > 5`) |
| --- | --- | --- |
| **Recall** (no-shows captured) | **76.85%** | 31.2% |
| **Precision** | **38.74%** | 42.4% |
| **F1 Score** | **0.5151** | 0.3593 |
| **ROC-AUC** | **0.7048** | N/A |

- Features used strictly at prediction time: `lead_time_days`, `start_hour`, `day_of_week`, `is_weekend`, `opt_in_reminders`, `prior_no_shows` (computed strictly from earlier completed bookings — zero data leakage), `prior_bookings`, `class_name`, `age_group`, `booking_source`.
- Precision (`38.74%`) is reported honestly (slightly below `40%`) due to class imbalance and cold-start visitors with no prior booking history.

### Other Evaluated Modules
- **Enquiry Information Extraction:** Passed held-out test set of 40 EN/TA/Tanglish enquiries (≥80% accuracy on class type and preferred day).
- **Feedback Classification:** Passed labelled test set of 50 notes across `price`, `timing`, `distance`, `crowding`, and `trainer` (≥38/50 correct).

See [PROJECT_DOCUMENTATION.md](PROJECT_DOCUMENTATION.md) for full architecture, schema, API structure, and known limitations.

---

## AI Usage Record
See [AI_USAGE.md](AI_USAGE.md) for the complete AI usage log.

## Rules
Dummy or synthetic data only. Never commit secrets. Work on branches and open pull requests.
