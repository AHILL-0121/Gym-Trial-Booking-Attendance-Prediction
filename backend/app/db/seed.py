"""Idempotent seed script generating roles, staff, trainers, classes, schedules,
and 6 months of realistic synthetic gym trial data (zero real personal information).

Run from backend/:
    .\\.venv\\Scripts\\python.exe -m app.db.seed
"""

from __future__ import annotations

import random
import secrets
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from typing import Dict, List, Set, Tuple

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models.entities import (
    ActiveOffer,
    Attendance,
    AuditLog,
    Booking,
    BookingHistory,
    ClassSchedule,
    EnquiryRecord,
    FollowUpRecord,
    HolidayClosure,
    MessageOutbox,
    Role,
    Trainer,
    TrialClass,
    User,
    Waitlist,
    WeeklyScheduleTemplate,
)
from app.models.enums import (
    AttendanceStatus,
    BookingSource,
    BookingStatus,
    FeedbackCategory,
    FollowUpOutcome,
    MessageStatus,
    MessageType,
    RoleName,
    ScheduleStatus,
    WaitlistStatus,
)

# Synthetic demo credentials (local development only — never use in production).
DEMO_USERS = [
    ("manager@apexpulse.local", "Priya Ramanathan", "Manager@123", RoleName.MANAGER, None),
    ("frontdesk@apexpulse.local", "Karthik Subramanian", "FrontDesk@123", RoleName.FRONT_DESK, None),
    ("arjun.trainer@apexpulse.local", "Arjun Krishnan", "Trainer@123", RoleName.TRAINER, "Strength Training"),
    ("divya.trainer@apexpulse.local", "Divya Narayanan", "Trainer@123", RoleName.TRAINER, "Cardio"),
    ("meera.trainer@apexpulse.local", "Meera Sundaram", "Trainer@123", RoleName.TRAINER, "Yoga"),
    ("vikram.trainer@apexpulse.local", "Vikram Balasubramanian", "Trainer@123", RoleName.TRAINER, "Zumba"),
    ("sanjay.trainer@apexpulse.local", "Sanjay Venkatesh", "Trainer@123", RoleName.TRAINER, "Functional Training"),
]

CLASS_DEFS = [
    (
        "Strength Training",
        "strength-training",
        "Guided barbell, dumbbell, and compound-lift fundamentals focused on safe form and progressive overload.",
        60,
        12,
    ),
    (
        "Cardio",
        "cardio",
        "High-energy endurance conditioning combining treadmill sprints, rowing intervals, and stamina drills.",
        45,
        14,
    ),
    (
        "Yoga",
        "yoga",
        "Mindful mobility, flexibility, core balance, and breathing sessions suited for all experience levels.",
        60,
        15,
    ),
    (
        "Zumba",
        "zumba",
        "Upbeat dance-fitness workout blending high-tempo music with full-body calorie-burning routines.",
        45,
        16,
    ),
    (
        "Functional Training",
        "functional-training",
        "Dynamic kettlebell, battle rope, TRX, and core stability circuits built for everyday athletic power.",
        50,
        12,
    ),
]

FIRST_NAMES = [
    "Aarav", "Abhinav", "Aditi", "Aishwarya", "Akash", "Ananya", "Anirudh", "Aravind",
    "Bala", "Deepak", "Deepika", "Dinesh", "Gayathri", "Gokul", "Harini", "Harish",
    "Ishaan", "Janani", "Kavin", "Kavya", "Keerthi", "Lakshmi", "Madhav", "Manoj",
    "Nandini", "Nikhil", "Nithya", "Pavithra", "Pranav", "Praveen", "Preethi", "Ragul",
    "Rajesh", "Ramya", "Rohan", "Sabari", "Sahana", "Saravanan", "Shruti", "Siddharth",
    "Sneha", "Surya", "Swathi", "Tharun", "Varun", "Vignesh", "Vidya", "Yamini",
]

LAST_NAMES = [
    "Rajan", "Kumar", "Shankar", "Mohan", "Iyer", "Menon", "Reddy", "Pillai",
    "Selvam", "Pandian", "Murugan", "Krishnamurthy", "Chandran", "Gopal", "Balaji",
    "Baskar", "Venkat", "Prakash", "Senthil", "Natarajan", "Velu", "Ramesh", "Kishore",
]

AGE_GROUPS = ["18-24", "25-34", "35-44", "45+"]
FITNESS_GOALS = [
    "Weight loss",
    "Muscle gain",
    "Improve stamina",
    "Flexibility & stress relief",
    "Posture & back pain relief",
    "General fitness",
    "Strength & toning",
    "Wedding fitness prep",
]

ENQUIRY_TEMPLATES_EN = [
    "My {companion} and I want to try {cls} {day}, {tod} only. Looking for {goal}.",
    "Hi, is there any free {cls} trial available {day} {tod}? I want to focus on {goal}.",
    "Can I book {party} slots for {cls} {day} {tod}? We are beginners aiming for {goal}.",
    "Interested in trying {cls} {day} around {tod}. Goal is {goal}.",
    "Looking for a {cls} session {day} in the {tod} for {party} people.",
    "Do you have {cls} classes {day} {tod}? Need help with {goal}.",
    "Want to join a free trial for {cls} {day} {tod}. Mainly want {goal}.",
    "Please suggest available {cls} trial slots {day} {tod} for {party} of us.",
]

ENQUIRY_TEMPLATES_TA = [
    "Naalai {tod} {cls} trial irukka? {party} per varuvom, goal {goal}.",
    "Indha {day} {tod} {cls} class book panna mudiyuma? {goal} venum.",
    "நாளை {tod} {cls} trial slot கிடைக்குமா? {goal} தேவை.",
    "இந்த வாரம் {day} {tod} {cls} வகுப்பு இருக்கா? {party} பேர் வரணும்.",
    "Vanakkam, {cls} trial {day} {tod} irukka? Beginner, goal {goal}.",
]

FEEDBACK_NOTES = {
    FeedbackCategory.PRICE: [
        "Liked the gym facility but the monthly membership fee feels slightly high for my current budget.",
        "Price is higher than the studio near my office; asked if a student or quarterly discount opens up.",
        "Waiting for a festive offer because annual plan pricing feels steep right now.",
        "Great session, but looking for a more affordable membership package.",
        "Cost of personal training add-on made the total plan too expensive.",
    ],
    FeedbackCategory.TIMING: [
        "Evening 7 PM batch clashes with my office shift timings; needs an earlier 6 AM slot.",
        "Weekend schedule doesn't match my family commitments right now.",
        "Loved the workout but late morning slots are not available on weekdays.",
        "Commute traffic at 6 PM makes it hard to reach before the class starts.",
        "Requested a slightly later 8 PM option before committing to membership.",
    ],
    FeedbackCategory.DISTANCE: [
        "Gym is about 7 km from home so daily travel feels tiring during weekdays.",
        "Great vibe inside, though location is a bit far compared to another branch near my house.",
        "Relocating to another neighbourhood next month so distance will be an issue.",
        "Parking was fine but travel time from work makes it tough to attend regularly.",
        "Preferred a closer gym within walking distance.",
    ],
    FeedbackCategory.CROWDING: [
        "The floor felt slightly crowded during peak evening hour; had to wait for dumbbells.",
        "Loved the class energy, though the cardio zone was busy around 6:30 PM.",
        "Prefers quieter sessions with fewer people per batch.",
        "Locker area felt tight after the Zumba session finished.",
        "Would prefer slightly smaller batch sizes for Strength Training.",
    ],
    FeedbackCategory.TRAINER: [
        "Wanted more one-on-one posture correction during the beginner strength session.",
        "Trainer moved a bit fast for first-timers during the functional circuit.",
        "Looking for a female trainer option specifically for evening sessions.",
        "Felt the warm-up instructions could be clearer for someone new to gym workouts.",
        "Enjoyed the class overall but expected more personalized goal tracking.",
    ],
}

THINKING_NOTES = [
    "Enjoyed the trial session and wants to check with spouse before enrolling.",
    "Comparing two gyms nearby; asked for details on quarterly vs monthly plans.",
    "Interested in joining next week after salary credit.",
    "Liked the trainer and vibe; wants to try one more look at peak-hour availability.",
    "Planning to join with a colleague once their travel schedule settles.",
]

JOINED_NOTES = [
    "Signed up immediately after the trial for a 3-month transformation plan.",
    "Loved the energy and booked a 6-month membership at front desk.",
    "Converted on the same day using the approved welcome discount offer.",
    "Enrolled in annual membership with evening batch preference.",
]

CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def _make_booking_code(rng: random.Random, used_codes: Set[str]) -> str:
    while True:
        code = "APX-" + "".join(rng.choice(CODE_ALPHABET) for _ in range(6))
        if code not in used_codes:
            used_codes.add(code)
            return code


def _compute_no_show_prob(
    lead_time_days: int,
    start_hour: int,
    weekday: int,
    opt_in_reminders: bool,
    prior_no_shows: int,
    class_name: str,
) -> float:
    """Realistic latent no-show probability for ML training (no future leakage)."""
    prob = 0.14
    if lead_time_days >= 7:
        prob += 0.22
    elif lead_time_days >= 4:
        prob += 0.11
    elif lead_time_days == 0:
        prob -= 0.06

    if start_hour <= 6 or start_hour >= 20:
        prob += 0.10
    elif start_hour in (7, 18):
        prob -= 0.03

    if weekday in (0, 1):  # Monday / Tuesday slight drop-off
        prob += 0.05
    elif weekday in (5, 6):  # Weekend better turnout
        prob -= 0.05

    if not opt_in_reminders:
        prob += 0.13

    if prior_no_shows >= 2:
        prob += 0.30
    elif prior_no_shows == 1:
        prob += 0.16

    if class_name == "Zumba":
        prob -= 0.03
    elif class_name == "Strength Training":
        prob += 0.02

    return max(0.04, min(0.88, prob))


def seed_database(db: Session, *, reset_if_needed: bool = False) -> dict:
    """Populate roles, users, trainers, classes, schedules, and 6 months of synthetic data."""
    existing_bookings = int(db.execute(select(func.count(Booking.id))).scalar_one())
    if existing_bookings >= 1500 and not reset_if_needed:
        return {
            "status": "already_seeded",
            "bookings": existing_bookings,
            "enquiries": int(db.execute(select(func.count(EnquiryRecord.id))).scalar_one()),
            "follow_ups": int(db.execute(select(func.count(FollowUpRecord.id))).scalar_one()),
        }

    rng = random.Random(42)
    today = date.today()
    now_utc = datetime.now(timezone.utc)

    # 1. Roles
    role_descriptions = {
        RoleName.VISITOR: "Public guest who can browse, book, manage trials, and join waitlists without an account.",
        RoleName.FRONT_DESK: "Operations staff managing bookings, check-ins, waitlists, outbox approvals, and follow-ups.",
        RoleName.TRAINER: "Coach who views only assigned classes and marks attendance for their own roster.",
        RoleName.MANAGER: "Administrator with timetable, trainer, holiday, offer, audit log, and analytics access.",
    }
    roles_by_name: Dict[str, Role] = {}
    for role_enum, desc in role_descriptions.items():
        role = db.execute(select(Role).where(Role.name == role_enum.value)).scalar_one_or_none()
        if role is None:
            role = Role(name=role_enum.value, description=desc)
            db.add(role)
            db.flush()
        roles_by_name[role_enum.value] = role

    # 2. Demo Users & Trainers
    trainer_bios = {
        "Strength Training": "CSCS-certified strength coach specializing in safe barbell progression and hypertrophy.",
        "Cardio": "Endurance & HIIT specialist with 7 years of conditioning and marathon prep experience.",
        "Yoga": "RYT-500 instructor focused on spinal mobility, breathwork, and beginner-friendly alignment.",
        "Zumba": "Licensed dance-fitness instructor known for high-energy music and inclusive choreography.",
        "Functional Training": "Athletic movement coach specializing in kettlebells, TRX, and core stability circuits.",
    }
    trainers_by_class: Dict[str, Trainer] = {}
    manager_user: User | None = None
    front_desk_user: User | None = None

    for idx, (email, full_name, plain_pw, role_enum, spec) in enumerate(DEMO_USERS):
        user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
        if user is None:
            user = User(
                email=email,
                full_name=full_name,
                password_hash=hash_password(plain_pw),
                role_id=roles_by_name[role_enum.value].id,
                is_active=True,
            )
            db.add(user)
            db.flush()

        if role_enum == RoleName.MANAGER:
            manager_user = user
        elif role_enum == RoleName.FRONT_DESK:
            front_desk_user = user
        elif role_enum == RoleName.TRAINER and spec is not None:
            trainer = db.execute(select(Trainer).where(Trainer.user_id == user.id)).scalar_one_or_none()
            if trainer is None:
                trainer = Trainer(
                    user_id=user.id,
                    full_name=full_name,
                    specialization=spec,
                    bio=trainer_bios[spec],
                    phone=f"984000100{idx}",
                    is_active=True,
                )
                db.add(trainer)
                db.flush()
            trainers_by_class[spec] = trainer

    # 3. Trial Classes (5 required types)
    classes_by_name: Dict[str, TrialClass] = {}
    for name, slug, desc, dur, cap in CLASS_DEFS:
        tc = db.execute(select(TrialClass).where(TrialClass.name == name)).scalar_one_or_none()
        if tc is None:
            tc = TrialClass(
                name=name,
                slug=slug,
                description=desc,
                default_duration_minutes=dur,
                default_capacity=cap,
                is_active=True,
            )
            db.add(tc)
            db.flush()
        classes_by_name[name] = tc

    # 4. Active Offers (only manager-approved active offers are used by AI follow-up generation)
    existing_offers = int(db.execute(select(func.count(ActiveOffer.id))).scalar_one())
    offer_objs: List[ActiveOffer] = []
    if existing_offers == 0:
        offer_specs = [
            (
                "Zero Joining Fee Welcome",
                "Waived registration fee for trial visitors enrolling within 7 days of their trial.",
                "Zero joining fee (save ₹1,500) on 3-month+ plans",
                today - timedelta(days=20),
                today + timedelta(days=45),
                True,
            ),
            (
                "New Member 15% Off",
                "Flat 15% discount on your first quarterly membership after completing a free trial.",
                "15% off first 3-month membership",
                today - timedelta(days=10),
                today + timedelta(days=30),
                True,
            ),
            (
                "Bring-a-Buddy Bonus",
                "Enroll together with a friend or spouse and receive 2 bonus personal training check-ins.",
                "2 free PT assessment sessions when joining with a partner",
                today - timedelta(days=5),
                today + timedelta(days=60),
                True,
            ),
            (
                "Monsoon Flash Offer (Expired)",
                "Previous seasonal promotion kept inactive for history.",
                "20% off annual plan",
                today - timedelta(days=95),
                today - timedelta(days=40),
                False,
            ),
        ]
        for title, desc, disc, vf, vu, is_act in offer_specs:
            off = ActiveOffer(
                title=title,
                description=desc,
                discount_text=disc,
                valid_from=vf,
                valid_until=vu,
                is_active=is_act,
                approved_by_user_id=manager_user.id if manager_user else None,
            )
            db.add(off)
            offer_objs.append(off)
        db.flush()
    else:
        offer_objs = list(db.execute(select(ActiveOffer)).scalars().all())

    active_offer_ids = [o.id for o in offer_objs if o.is_active]

    # 5. Holiday Closures
    holiday_dates: Dict[date, str] = {}
    holiday_specs = [
        (today - timedelta(days=47), "Diwali Festival Closure", "Gym closed for festive maintenance and staff holiday."),
        (today - timedelta(days=128), "Independence Day Maintenance", "Annual deep cleaning and equipment calibration."),
    ]
    for h_date, h_title, h_reason in holiday_specs:
        holiday_dates[h_date] = h_title
        exists = db.execute(select(HolidayClosure).where(HolidayClosure.closure_date == h_date)).scalar_one_or_none()
        if exists is None:
            db.add(
                HolidayClosure(
                    closure_date=h_date,
                    title=h_title,
                    reason=h_reason,
                    affected_bookings_count=0,
                    declared_by_user_id=manager_user.id if manager_user else None,
                )
            )
    db.flush()

    # 6. Weekly Schedule Templates (balanced morning + evening across Mon–Sun)
    template_plan = [
        # (class_name, days, start_time, end_time, cap)
        ("Strength Training", [0, 2, 4, 5], time(6, 0), time(7, 0), 12),
        ("Strength Training", [0, 1, 3, 4], time(18, 0), time(19, 0), 12),
        ("Cardio", [1, 3, 5, 6], time(7, 0), time(7, 45), 14),
        ("Cardio", [0, 2, 4], time(19, 0), time(19, 45), 14),
        ("Yoga", [0, 2, 4, 6], time(6, 30), time(7, 30), 15),
        ("Yoga", [1, 3, 5], time(17, 30), time(18, 30), 15),
        ("Zumba", [1, 3, 5], time(18, 30), time(19, 15), 16),
        ("Zumba", [5, 6], time(9, 0), time(9, 45), 16),
        ("Functional Training", [0, 2, 4], time(7, 30), time(8, 20), 12),
        ("Functional Training", [1, 3, 5], time(20, 0), time(20, 50), 12),
    ]

    templates: List[WeeklyScheduleTemplate] = list(
        db.execute(select(WeeklyScheduleTemplate)).scalars().all()
    )
    if not templates:
        for cls_name, days, st, et, cap in template_plan:
            tc = classes_by_name[cls_name]
            tr = trainers_by_class[cls_name]
            for d in days:
                tmpl = WeeklyScheduleTemplate(
                    trial_class_id=tc.id,
                    trainer_id=tr.id,
                    day_of_week=d,
                    start_time=st,
                    end_time=et,
                    max_capacity=cap,
                    is_active=True,
                )
                db.add(tmpl)
                templates.append(tmpl)
        db.flush()

    templates_by_dow: Dict[int, List[WeeklyScheduleTemplate]] = defaultdict(list)
    for tmpl in templates:
        templates_by_dow[tmpl.day_of_week].append(tmpl)

    # 7. Generate 180 days of historical schedules + 14 days upcoming
    start_date = today - timedelta(days=180)
    end_date = today + timedelta(days=14)
    class_name_by_id = {tc.id: tc.name for tc in classes_by_name.values()}

    past_schedules: List[ClassSchedule] = []
    upcoming_schedules: List[ClassSchedule] = []

    cursor_date = start_date
    while cursor_date <= end_date:
        dow = cursor_date.weekday()
        is_holiday = cursor_date in holiday_dates
        for tmpl in templates_by_dow[dow]:
            sched_status = (
                ScheduleStatus.CANCELLED_HOLIDAY.value
                if is_holiday
                else (ScheduleStatus.COMPLETED.value if cursor_date < today else ScheduleStatus.SCHEDULED.value)
            )
            sched = ClassSchedule(
                trial_class_id=tmpl.trial_class_id,
                trainer_id=tmpl.trainer_id,
                template_id=tmpl.id,
                session_date=cursor_date,
                start_time=tmpl.start_time,
                end_time=tmpl.end_time,
                max_capacity=tmpl.max_capacity,
                booked_count=0,
                status=sched_status,
                is_holiday_affected=is_holiday,
            )
            db.add(sched)
            if not is_holiday:
                if cursor_date < today:
                    past_schedules.append(sched)
                else:
                    upcoming_schedules.append(sched)
        cursor_date += timedelta(days=1)
    db.flush()

    # 8. Build a realistic visitor pool (some repeat visitors with history!)
    visitor_pool: List[Tuple[str, str, str, str]] = []
    used_mobiles: Set[str] = set()
    for _ in range(1300):
        while True:
            mob = f"{rng.choice(['9', '8', '7', '6'])}{rng.randint(100000000, 999999999)}"
            if mob not in used_mobiles:
                used_mobiles.add(mob)
                break
        name = f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"
        age_grp = rng.choices(AGE_GROUPS, weights=[0.28, 0.42, 0.21, 0.09])[0]
        goal = rng.choice(FITNESS_GOALS)
        visitor_pool.append((name, mob, age_grp, goal))

    # Track prior no-show count per mobile number strictly chronologically (zero ML leakage)
    prior_no_shows_map: Dict[str, int] = defaultdict(int)
    used_codes: Set[str] = set()
    upcoming_mobile_used: Set[str] = set()

    total_bookings_created = 0
    attended_bookings: List[Booking] = []
    not_interested_bookings: List[Booking] = []
    thinking_bookings: List[Booking] = []
    joined_bookings: List[Booking] = []

    past_schedules.sort(key=lambda s: (s.session_date, s.start_time, s.id))

    # Target ~1,650 historical bookings over 6 months (plus ~55 upcoming bookings)
    for sched in past_schedules:
        cls_name = class_name_by_id[sched.trial_class_id]
        # Slightly busier evenings and weekends
        base_fill = rng.randint(2, 5)
        if sched.start_time.hour in (18, 19) or sched.session_date.weekday() in (5, 6):
            base_fill += rng.randint(1, 3)
        target_for_slot = min(sched.max_capacity, max(0, base_fill - 1 if rng.random() < 0.35 else base_fill))
        if target_for_slot == 0:
            continue

        chosen_visitors = rng.sample(visitor_pool, k=min(target_for_slot, len(visitor_pool)))
        active_in_slot = 0

        for name, mobile, age_grp, goal in chosen_visitors:
            lead_time_days = rng.choices(
                [0, 1, 2, 3, 4, 5, 6, 7, 10, 12],
                weights=[0.12, 0.20, 0.18, 0.13, 0.09, 0.07, 0.06, 0.06, 0.05, 0.04],
            )[0]
            booked_dt = datetime.combine(
                sched.session_date - timedelta(days=lead_time_days),
                time(rng.randint(8, 21), rng.randint(0, 59)),
                tzinfo=timezone.utc,
            )
            opt_in = rng.random() < 0.86
            source = rng.choices(
                [BookingSource.WEB.value, BookingSource.CHATBOT.value, BookingSource.FRONT_DESK.value],
                weights=[0.62, 0.20, 0.18],
            )[0]

            # ~8% cancelled before class
            if rng.random() < 0.08:
                final_status = BookingStatus.CANCELLED.value
                cancel_dt = booked_dt + timedelta(hours=rng.randint(2, 36))
                outcome = None
                outcome_reason = None
            else:
                p_no_show = _compute_no_show_prob(
                    lead_time_days=lead_time_days,
                    start_hour=sched.start_time.hour,
                    weekday=sched.session_date.weekday(),
                    opt_in_reminders=opt_in,
                    prior_no_shows=prior_no_shows_map[mobile],
                    class_name=cls_name,
                )
                if rng.random() < p_no_show:
                    final_status = BookingStatus.NO_SHOW.value
                    prior_no_shows_map[mobile] += 1
                    outcome = None
                    outcome_reason = None
                else:
                    final_status = BookingStatus.ATTENDED.value
                    outcome = rng.choices(
                        [
                            FollowUpOutcome.JOINED.value,
                            FollowUpOutcome.THINKING.value,
                            FollowUpOutcome.NOT_INTERESTED.value,
                        ],
                        weights=[0.30, 0.36, 0.34],
                    )[0]
                    outcome_reason = (
                        rng.choice(["price", "timing", "distance", "crowding", "trainer"])
                        if outcome == FollowUpOutcome.NOT_INTERESTED.value
                        else None
                    )
                cancel_dt = None
                active_in_slot += 1

            booking = Booking(
                booking_code=_make_booking_code(rng, used_codes),
                schedule_id=sched.id,
                visitor_name=name,
                mobile_number=mobile,
                age_group=age_grp,
                fitness_goal=goal,
                opt_in_reminders=opt_in,
                status=final_status,
                booking_source=source,
                lead_time_days=lead_time_days,
                booked_at=booked_dt,
                cancelled_at=cancel_dt,
                cancellation_reason="Schedule conflict" if cancel_dt else None,
                outcome=outcome,
                outcome_reason=outcome_reason,
            )
            db.add(booking)
            db.flush()
            total_bookings_created += 1

            # Booking history
            db.add(
                BookingHistory(
                    booking_id=booking.id,
                    from_status=None,
                    to_status=BookingStatus.CONFIRMED.value,
                    note="Trial booking created (synthetic history).",
                    created_at=booked_dt,
                )
            )
            if final_status == BookingStatus.CANCELLED.value:
                db.add(
                    BookingHistory(
                        booking_id=booking.id,
                        from_status=BookingStatus.CONFIRMED.value,
                        to_status=BookingStatus.CANCELLED.value,
                        note="Visitor cancelled prior to 2-hour cutoff.",
                        created_at=cancel_dt or booked_dt,
                    )
                )
            elif final_status == BookingStatus.ATTENDED.value:
                checkin_dt = datetime.combine(sched.session_date, sched.start_time, tzinfo=timezone.utc) - timedelta(
                    minutes=rng.randint(3, 18)
                )
                db.add(
                    Attendance(
                        booking_id=booking.id,
                        schedule_id=sched.id,
                        status=AttendanceStatus.ATTENDED.value,
                        checked_in_at=checkin_dt,
                        checked_in_by_user_id=front_desk_user.id if front_desk_user else None,
                        marked_attended_at=checkin_dt + timedelta(minutes=15),
                        notes="Completed full trial session.",
                    )
                )
                db.add(
                    BookingHistory(
                        booking_id=booking.id,
                        from_status=BookingStatus.CONFIRMED.value,
                        to_status=BookingStatus.ATTENDED.value,
                        note="Checked in and marked attended.",
                        created_at=checkin_dt + timedelta(minutes=15),
                    )
                )
                attended_bookings.append(booking)
                if outcome == FollowUpOutcome.NOT_INTERESTED.value:
                    not_interested_bookings.append(booking)
                elif outcome == FollowUpOutcome.THINKING.value:
                    thinking_bookings.append(booking)
                elif outcome == FollowUpOutcome.JOINED.value:
                    joined_bookings.append(booking)
            else:
                mark_dt = datetime.combine(sched.session_date, sched.end_time, tzinfo=timezone.utc) + timedelta(
                    minutes=5
                )
                db.add(
                    Attendance(
                        booking_id=booking.id,
                        schedule_id=sched.id,
                        status=AttendanceStatus.NO_SHOW.value,
                        notes="Auto-marked no-show after class ended.",
                    )
                )
                db.add(
                    BookingHistory(
                        booking_id=booking.id,
                        from_status=BookingStatus.CONFIRMED.value,
                        to_status=BookingStatus.NO_SHOW.value,
                        note="Not marked attended by class end time.",
                        created_at=mark_dt,
                    )
                )

        sched.booked_count = min(sched.max_capacity, active_in_slot)

    # 9. Upcoming bookable slots (strictly <= 1 upcoming booking per mobile number!)
    upcoming_schedules.sort(key=lambda s: (s.session_date, s.start_time, s.id))
    upcoming_visitor_idx = 0
    full_slot_for_waitlist: ClassSchedule | None = None

    for idx, sched in enumerate(upcoming_schedules[:24]):
        # Fill the very first evening slot to capacity so Waitlist UI has real entries immediately
        if idx == 1:
            target = sched.max_capacity
            full_slot_for_waitlist = sched
        else:
            target = min(sched.max_capacity - 1, rng.randint(2, 6))

        booked_here = 0
        while booked_here < target and upcoming_visitor_idx < len(visitor_pool):
            name, mobile, age_grp, goal = visitor_pool[upcoming_visitor_idx]
            upcoming_visitor_idx += 1
            if mobile in upcoming_mobile_used:
                continue
            upcoming_mobile_used.add(mobile)

            lead_days = max(0, (sched.session_date - today).days + rng.randint(0, 5))
            opt_in = rng.random() < 0.88
            booking = Booking(
                booking_code=_make_booking_code(rng, used_codes),
                schedule_id=sched.id,
                visitor_name=name,
                mobile_number=mobile,
                age_group=age_grp,
                fitness_goal=goal,
                opt_in_reminders=opt_in,
                status=BookingStatus.CONFIRMED.value,
                booking_source=rng.choice([BookingSource.WEB.value, BookingSource.CHATBOT.value]),
                lead_time_days=lead_days,
                booked_at=now_utc - timedelta(days=rng.randint(0, 5)),
            )
            db.add(booking)
            db.flush()
            total_bookings_created += 1
            booked_here += 1

            db.add(
                BookingHistory(
                    booking_id=booking.id,
                    from_status=None,
                    to_status=BookingStatus.CONFIRMED.value,
                    note="Upcoming trial booking confirmed.",
                )
            )

            # Seed sample outbox drafts respecting opt-in & unique dedupe_key
            if booked_here <= 2:
                dedupe = f"booking_confirmation:{booking.id}"
                if opt_in:
                    db.add(
                        MessageOutbox(
                            booking_id=booking.id,
                            recipient_mobile=mobile,
                            recipient_name=name,
                            message_type=MessageType.BOOKING_CONFIRMATION.value,
                            dedupe_key=dedupe,
                            draft_body=(
                                f"Hi {name}, your APEX PULSE trial ({class_name_by_id[sched.trial_class_id]}) "
                                f"is confirmed for {sched.session_date} at {sched.start_time.strftime('%H:%M')}. "
                                f"Booking code: {booking.booking_code}."
                            ),
                            status=MessageStatus.PENDING_REVIEW.value,
                            scheduled_for=now_utc,
                        )
                    )
                else:
                    db.add(
                        MessageOutbox(
                            booking_id=booking.id,
                            recipient_mobile=mobile,
                            recipient_name=name,
                            message_type=MessageType.BOOKING_CONFIRMATION.value,
                            dedupe_key=dedupe,
                            draft_body="(Skipped — visitor opted out of reminder messages)",
                            status=MessageStatus.SKIPPED_OPT_OUT.value,
                        )
                    )
        sched.booked_count = booked_here

    # Seed 3 waitlist entries on the full upcoming slot
    if full_slot_for_waitlist is not None:
        for pos in range(1, 4):
            name, mobile, age_grp, goal = visitor_pool[upcoming_visitor_idx]
            upcoming_visitor_idx += 1
            upcoming_mobile_used.add(mobile)
            db.add(
                Waitlist(
                    schedule_id=full_slot_for_waitlist.id,
                    visitor_name=name,
                    mobile_number=mobile,
                    age_group=age_grp,
                    fitness_goal=goal,
                    opt_in_reminders=True,
                    position=pos,
                    status=WaitlistStatus.WAITING.value,
                )
            )

    # 10. Post-trial follow-up notes (>= 150 required -> we seed ~200+ covering all 5 categories!)
    follow_up_count = 0
    categories = [
        FeedbackCategory.PRICE,
        FeedbackCategory.TIMING,
        FeedbackCategory.DISTANCE,
        FeedbackCategory.CROWDING,
        FeedbackCategory.TRAINER,
    ]
    for i, b in enumerate(not_interested_bookings[:135]):
        cat = categories[i % len(categories)]
        note = rng.choice(FEEDBACK_NOTES[cat])
        b.outcome_reason = cat.value
        db.add(
            FollowUpRecord(
                booking_id=b.id,
                outcome=FollowUpOutcome.NOT_INTERESTED.value,
                not_interested_reason=cat.value,
                notes=note,
                ai_reason_category=cat.value,
                created_by_user_id=front_desk_user.id if front_desk_user else None,
            )
        )
        follow_up_count += 1

    for b in thinking_bookings[:55]:
        chosen_offer_id = rng.choice(active_offer_ids) if active_offer_ids else None
        db.add(
            FollowUpRecord(
                booking_id=b.id,
                outcome=FollowUpOutcome.THINKING.value,
                notes=rng.choice(THINKING_NOTES),
                next_follow_up_date=today + timedelta(days=rng.randint(2, 7)),
                offer_id=chosen_offer_id,
                created_by_user_id=front_desk_user.id if front_desk_user else None,
            )
        )
        follow_up_count += 1

    for b in joined_bookings[:30]:
        db.add(
            FollowUpRecord(
                booking_id=b.id,
                outcome=FollowUpOutcome.JOINED.value,
                notes=rng.choice(JOINED_NOTES),
                created_by_user_id=front_desk_user.id if front_desk_user else None,
            )
        )
        follow_up_count += 1

    # 11. Free-text customer enquiry messages (>= 200 required -> we seed 220!)
    days_phrases = ["tomorrow", "this weekend", "Saturday", "Sunday", "Monday", "next week", "Friday"]
    tods = ["morning", "mornings only", "evening", "after 6 PM", "early morning"]
    companions = ["wife", "husband", "friend", "brother", "colleague"]
    enquiries_created = 0
    class_names_list = [c[0] for c in CLASS_DEFS]

    for i in range(220):
        cls = rng.choice(class_names_list)
        day = rng.choice(days_phrases)
        tod = rng.choice(tods)
        goal = rng.choice(FITNESS_GOALS).lower()
        party = rng.choices([1, 2, 3], weights=[0.58, 0.34, 0.08])[0]
        is_tamil = i % 5 == 0
        if is_tamil:
            tmpl = rng.choice(ENQUIRY_TEMPLATES_TA)
            lang = "ta"
        else:
            tmpl = rng.choice(ENQUIRY_TEMPLATES_EN)
            lang = "en"
        raw_text = tmpl.format(
            cls=cls,
            day=day,
            tod=tod,
            goal=goal,
            party=party,
            companion=rng.choice(companions),
        )
        db.add(
            EnquiryRecord(
                raw_text=raw_text,
                detected_language=lang,
                extracted_class_type=cls,
                extracted_party_size=party,
                extracted_preferred_day=day,
                extracted_preferred_time=tod,
                extracted_fitness_goal=goal,
                created_by_user_id=front_desk_user.id if front_desk_user else None,
                created_at=now_utc - timedelta(days=rng.randint(0, 170), hours=rng.randint(0, 23)),
            )
        )
        enquiries_created += 1

    # 12. Record initial seed audit log
    db.add(
        AuditLog(
            actor_user_id=manager_user.id if manager_user else None,
            actor_role=RoleName.MANAGER.value,
            action="system.seed_completed",
            entity_type="database",
            entity_id="synthetic_6m_dataset",
            details={
                "bookings": total_bookings_created,
                "enquiries": enquiries_created,
                "follow_ups": follow_up_count,
                "trial_classes": len(CLASS_DEFS),
                "trainers": len(trainers_by_class),
            },
        )
    )

    db.commit()
    return {
        "status": "seeded",
        "roles": len(roles_by_name),
        "users": len(DEMO_USERS),
        "trainers": len(trainers_by_class),
        "trial_classes": len(CLASS_DEFS),
        "schedules_created": len(past_schedules) + len(upcoming_schedules),
        "bookings": total_bookings_created,
        "enquiries": enquiries_created,
        "follow_ups": follow_up_count,
        "offers": len(offer_objs),
        "holidays": len(holiday_specs),
    }


def main() -> None:
    db = SessionLocal()
    try:
        summary = seed_database(db)
        print("Seed result:", summary)
    finally:
        db.close()


if __name__ == "__main__":
    main()
