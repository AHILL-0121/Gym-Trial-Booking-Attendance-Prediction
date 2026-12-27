# MONOLITH — Premium Gym Booking & Management Website

A full-stack luxury athletic club website featuring a cinematic Framer Motion landing page, real database-backed class scheduling, trial booking with unique booking codes, privacy-safe status lookup, role-based dashboards (**Visitor**, **Manager**, **Trainer**), in-app notifications, attendance tracking, and an honest Groq-ready AI concierge interface.

## Tech Stack

- **Frontend:** Next.js 15, React 19, TypeScript, Tailwind CSS, Framer Motion, Lucide React
- **Backend:** Python 3.13, FastAPI, SQLAlchemy 2.x, Pydantic v2, Argon2 password hashing, JWT (`python-jose`)
- **Database:** SQLite locally (WAL + foreign keys enabled), PostgreSQL-compatible relational schema
- **Testing:** Pytest (`httpx` / FastAPI `TestClient`) + Next.js production build

## Project Structure

```text
gym website/
├── backend/
│   ├── app/
│   │   ├── api/            # auth, classes, bookings, manager, trainer, notifications, chatbot
│   │   ├── core/           # config, database, security, RBAC deps, rate limiter
│   │   ├── models/         # SQLAlchemy entities (10 normalized tables)
│   │   ├── schemas/        # Pydantic v2 request/response schemas
│   │   ├── services/       # booking_code, notification_service, email_hooks, chatbot_service, audit_service
│   │   ├── seed.py         # idempotent seed for roles, class types & optional demo staff accounts
│   │   └── main.py         # FastAPI entry point
│   ├── tests/
│   │   └── test_api_workflows.py
│   └── requirements.txt
├── frontend/
│   ├── public/images/      # Local high-res dark luxury gym photography
│   └── src/
│       ├── app/            # /, /status, /login, /register, /dashboard, /manager, /trainer
│       ├── components/     # Navbar, BrandLogo, RoleGuard, StatusBadge, ChatbotWidget
│       ├── lib/            # api client, auth context, shared TypeScript types
│       └── styles/         # globals.css
├── .env.example
├── .gitignore
└── README.md
```

## Database Design

Normalized tables created automatically on backend startup:

1. `roles` (`VISITOR`, `MANAGER`, `TRAINER`)
2. `users` (unique normalized `email`, unique `mobile`, Argon2 `password_hash`)
3. `trainers` (linked to `users`)
4. `classes` (Strength Training, Cardio, Yoga, Zumba, Functional Training, Personal Training)
5. `class_schedules` (real manager-created sessions only — **no fake dates or random schedules**)
6. `bookings` (unique `GYM-XXXXXX` `booking_code`, atomic seat reservation)
7. `attendance` (unique per `booking_id`, tracks who marked and when)
8. `notifications` (in-app notifications for submitted / approved / rejected / cancelled)
9. `booking_status_history` (complete status transition trail)
10. `audit_logs` (manager approvals, schedule edits, attendance changes)

## Environment Setup

Copy `.env.example` values as needed:
- Backend optional file: `backend/.env`
- Frontend optional file: `frontend/.env.local` (defaults to `http://localhost:8000/api/v1`)

Key environment variables:
- `DATABASE_URL` (default: `sqlite:///./monolith_gym.db`)
- `JWT_SECRET_KEY` (replace with a strong random secret in production)
- `CORS_ORIGINS` (default: `http://localhost:3000,http://127.0.0.1:3000`)
- `SEED_DEMO_ACCOUNTS` (`true` for local demo staff accounts, set `false` for production)
- `GROQ_API_KEY` (reserved for future AI integration — never exposed to frontend)
- `EMAIL_PROVIDER`, `EMAIL_API_KEY`, `EMAIL_FROM_ADDRESS` (reserved for future email integration)

## Running Locally

### 1. Start the Backend (FastAPI)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\uvicorn.exe app.main:app --reload --host 0.0.0.0 --port 8000
```

API docs will be available at `http://localhost:8000/docs`.

### 2. Start the Frontend (Next.js)

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000`.

## Demo Staff Accounts

When `SEED_DEMO_ACCOUNTS=true` (default), the backend seeds:

| Role | Email | Password |
| :--- | :--- | :--- |
| **Manager** | `manager@monolithclub.com` | `Manager@2026!` |
| **Trainer** | `marcus@monolithclub.com` | `Trainer@2026!` |
| **Trainer** | `aria@monolithclub.com` | `Trainer@2026!` |

Visitors self-register at `/register`.

> **Important:** No fake schedules or fake bookings are seeded. Log in as Manager to publish real upcoming schedules, then register as a Visitor to request a trial booking.

## Running Tests & Build Verification

```powershell
# Backend workflow tests
cd backend
.\.venv\Scripts\pytest.exe -v

# Frontend production build
cd frontend
npm run build
```

## Future Integration Architecture

- **AI Assistant (Groq):** `backend/app/services/chatbot_service.py` provides a clean provider interface. Until `GROQ_API_KEY` is configured and wired in, both `/api/v1/chatbot/status` and `/api/v1/chatbot/message` accurately report that the AI assistant is currently unavailable (no fake responses).
- **Email Notifications:** `backend/app/services/email_hooks.py` defines event hooks (`on_booking_submitted`, `on_booking_approved`, `on_booking_rejected`, `on_booking_cancelled`) triggered cleanly by `notification_service.py` without sending emails in this phase.
