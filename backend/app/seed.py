"""
Idempotent database initializer.

Seeds ONLY:
- The 3 required roles: VISITOR, MANAGER, TRAINER
- Base class type definitions (Strength Training, Cardio, Yoga, Zumba,
  Functional Training, Personal Training)
- Optional local demo staff accounts (1 manager, 2 trainers) when
  SEED_DEMO_ACCOUNTS=true

IMPORTANT:
- Never seeds fake dates, random schedules, or fake booking records.
"""

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.models.entities import GymClass, Role, RoleName, Trainer, User


DEFAULT_ROLES = [
    (RoleName.VISITOR, "Guest / Member who browses schedules and submits trial bookings."),
    (RoleName.MANAGER, "Club manager who manages classes, schedules, approvals, and oversight."),
    (RoleName.TRAINER, "Assigned trainer who views rosters and records attendance."),
]

DEFAULT_CLASSES = [
    {
        "name": "Strength Training",
        "category": "Strength",
        "description": "Precision barbell and progressive resistance programming designed to build measurable power and structural resilience.",
        "duration_minutes": 60,
        "intensity": "High",
        "image_url": "/images/studio-cardio.jpg",
    },
    {
        "name": "Cardio",
        "category": "Cardio",
        "description": "Metabolic conditioning combining interval pacing, ergometer blocks, and controlled heart-rate recovery.",
        "duration_minutes": 45,
        "intensity": "High",
        "image_url": "/images/studio-cardio.jpg",
    },
    {
        "name": "Yoga",
        "category": "Mind & Body",
        "description": "Focused mobility, breathwork, and restorative flow in a quiet architectural studio.",
        "duration_minutes": 60,
        "intensity": "Low",
        "image_url": "/images/mind-body.jpg",
    },
    {
        "name": "Zumba",
        "category": "Cardio",
        "description": "High-energy rhythm-driven endurance training blending dynamic choreography with sustained aerobic output.",
        "duration_minutes": 50,
        "intensity": "Moderate",
        "image_url": "/images/studio-cardio.jpg",
    },
    {
        "name": "Functional Training",
        "category": "Functional",
        "description": "Multi-planar athletic conditioning built around kettlebells, sleds, core stability, and real-world movement.",
        "duration_minutes": 55,
        "intensity": "High",
        "image_url": "/images/studio-cardio.jpg",
    },
    {
        "name": "Personal Training",
        "category": "Coaching",
        "description": "Dedicated one-on-one coaching tailored to your biomechanics, training history, and long-term performance goals.",
        "duration_minutes": 60,
        "intensity": "Custom",
        "image_url": "/images/studio-cardio.jpg",
    },
]


def seed_database(db: Session) -> None:
    settings = get_settings()

    # 1. Roles
    role_map: dict[RoleName, Role] = {}
    for role_name, description in DEFAULT_ROLES:
        role = db.query(Role).filter(Role.name == role_name).first()
        if not role:
            role = Role(name=role_name, description=description)
            db.add(role)
            db.flush()
        role_map[role_name] = role

    # 2. Base class definitions (no schedules)
    for item in DEFAULT_CLASSES:
        existing = db.query(GymClass).filter(GymClass.name == item["name"]).first()
        if not existing:
            db.add(GymClass(**item, is_active=True))

    # 3. Demo staff accounts (only when enabled)
    if settings.SEED_DEMO_ACCOUNTS:
        manager_email = "manager@monolithclub.com"
        if not db.query(User).filter(User.email == manager_email).first():
            db.add(
                User(
                    full_name="Elena Vance",
                    email=manager_email,
                    mobile="+15550101001",
                    password_hash=hash_password("Manager@2026!"),
                    role_id=role_map[RoleName.MANAGER].id,
                    is_active=True,
                )
            )

        trainers_seed = [
            {
                "full_name": "Marcus Thorne",
                "email": "marcus@monolithclub.com",
                "mobile": "+15550102001",
                "password": "Trainer@2026!",
                "specialty": "Strength & Functional Conditioning",
                "bio": "Former national strength coach specializing in barbell mechanics and athletic durability.",
            },
            {
                "full_name": "Aria Sato",
                "email": "aria@monolithclub.com",
                "mobile": "+15550102002",
                "password": "Trainer@2026!",
                "specialty": "Mobility, Yoga & Cardio Conditioning",
                "bio": "Movement specialist uniting breath-led recovery with precision metabolic intervals.",
            },
        ]

        for t in trainers_seed:
            user = db.query(User).filter(User.email == t["email"]).first()
            if not user:
                user = User(
                    full_name=t["full_name"],
                    email=t["email"],
                    mobile=t["mobile"],
                    password_hash=hash_password(t["password"]),
                    role_id=role_map[RoleName.TRAINER].id,
                    is_active=True,
                )
                db.add(user)
                db.flush()
            if not db.query(Trainer).filter(Trainer.user_id == user.id).first():
                db.add(
                    Trainer(
                        user_id=user.id,
                        specialty=t["specialty"],
                        bio=t["bio"],
                        is_active=True,
                    )
                )

    db.commit()
