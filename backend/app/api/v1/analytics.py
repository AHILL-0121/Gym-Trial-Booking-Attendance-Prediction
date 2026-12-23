"""Manager Analytics API powered by real SQL aggregates from the database."""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import require_roles
from app.db.session import get_db
from app.models.entities import (
    Booking,
    ClassSchedule,
    FollowUpRecord,
    TrialClass,
    User,
    Waitlist,
)
from app.models.enums import BookingStatus, FollowUpOutcome, RoleName

router = APIRouter(prefix="/analytics", tags=["Analytics"])

WEEKDAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def _time_bucket(hour: int) -> str:
    if hour < 7:
        return "Early (5-7 AM)"
    if hour < 12:
        return "Morning (7-12 PM)"
    if hour < 16:
        return "Afternoon (12-4 PM)"
    if hour < 20:
        return "Evening (4-8 PM)"
    return "Late (8+ PM)"


def _lead_time_bucket(days: int) -> str:
    if days == 0:
        return "Same Day (0d)"
    if days <= 2:
        return "1-2 Days"
    if days <= 5:
        return "3-5 Days"
    return "6+ Days"


@router.get("/overview", summary="Interactive analytics datasets aggregated from live database")
def analytics_overview(
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    class_slug: Optional[str] = Query(default=None),
    _manager: User = Depends(require_roles(RoleName.MANAGER)),
    db: Session = Depends(get_db),
) -> dict:
    stmt = (
        select(Booking)
        .options(joinedload(Booking.schedule).joinedload(ClassSchedule.trial_class))
        .join(ClassSchedule, Booking.schedule_id == ClassSchedule.id)
        .join(TrialClass, ClassSchedule.trial_class_id == TrialClass.id)
    )
    if date_from:
        stmt = stmt.where(ClassSchedule.session_date >= date_from)
    if date_to:
        stmt = stmt.where(ClassSchedule.session_date <= date_to)
    if class_slug and class_slug.strip():
        stmt = stmt.where(TrialClass.slug == class_slug.strip().lower())

    bookings: List[Booking] = list(db.execute(stmt).scalars().all())

    by_month: Dict[str, Dict[str, int]] = defaultdict(
        lambda: {"total": 0, "attended": 0, "no_show": 0, "cancelled": 0}
    )
    status_counts: Dict[str, int] = defaultdict(int)
    by_class: Dict[str, Dict[str, int]] = defaultdict(
        lambda: {"total": 0, "attended": 0, "no_show": 0, "joined": 0}
    )
    by_weekday: Dict[int, Dict[str, int]] = {
        i: {"total": 0, "attended": 0, "no_show": 0} for i in range(7)
    }
    by_time: Dict[str, Dict[str, int]] = defaultdict(
        lambda: {"total": 0, "attended": 0, "no_show": 0}
    )
    by_lead: Dict[str, Dict[str, int]] = {
        "Same Day (0d)": {"total": 0, "attended": 0, "no_show": 0},
        "1-2 Days": {"total": 0, "attended": 0, "no_show": 0},
        "3-5 Days": {"total": 0, "attended": 0, "no_show": 0},
        "6+ Days": {"total": 0, "attended": 0, "no_show": 0},
    }

    for b in bookings:
        sched = b.schedule
        mk = sched.session_date.strftime("%Y-%m")
        cls_name = sched.trial_class.name if sched.trial_class else "Unknown"
        dow = sched.session_date.weekday()
        tb = _time_bucket(sched.start_time.hour)
        lb = _lead_time_bucket(b.lead_time_days)

        by_month[mk]["total"] += 1
        by_class[cls_name]["total"] += 1
        by_weekday[dow]["total"] += 1
        by_time[tb]["total"] += 1
        by_lead[lb]["total"] += 1
        status_counts[b.status] += 1

        if b.status == BookingStatus.ATTENDED.value:
            by_month[mk]["attended"] += 1
            by_class[cls_name]["attended"] += 1
            by_weekday[dow]["attended"] += 1
            by_time[tb]["attended"] += 1
            by_lead[lb]["attended"] += 1
            if b.outcome == FollowUpOutcome.JOINED.value:
                by_class[cls_name]["joined"] += 1
        elif b.status == BookingStatus.NO_SHOW.value:
            by_month[mk]["no_show"] += 1
            by_class[cls_name]["no_show"] += 1
            by_weekday[dow]["no_show"] += 1
            by_time[tb]["no_show"] += 1
            by_lead[lb]["no_show"] += 1
        elif b.status == BookingStatus.CANCELLED.value:
            by_month[mk]["cancelled"] += 1

    # Waitlist demand by class
    wl_stmt = (
        select(Waitlist)
        .options(joinedload(Waitlist.schedule).joinedload(ClassSchedule.trial_class))
        .join(ClassSchedule, Waitlist.schedule_id == ClassSchedule.id)
        .join(TrialClass, ClassSchedule.trial_class_id == TrialClass.id)
    )
    if class_slug and class_slug.strip():
        wl_stmt = wl_stmt.where(TrialClass.slug == class_slug.strip().lower())
    wl_rows = db.execute(wl_stmt).scalars().all()
    waitlist_by_class: Dict[str, Dict[str, int]] = defaultdict(
        lambda: {"total": 0, "waiting": 0, "offered": 0, "accepted": 0, "expired": 0}
    )
    for w in wl_rows:
        cname = w.schedule.trial_class.name if w.schedule and w.schedule.trial_class else "Unknown"
        waitlist_by_class[cname]["total"] += 1
        if w.status in waitlist_by_class[cname]:
            waitlist_by_class[cname][w.status] += 1

    # Follow-up monthly outcomes & reasons
    fu_stmt = (
        select(FollowUpRecord)
        .options(joinedload(FollowUpRecord.booking).joinedload(Booking.schedule).joinedload(ClassSchedule.trial_class))
        .join(Booking, FollowUpRecord.booking_id == Booking.id)
        .join(ClassSchedule, Booking.schedule_id == ClassSchedule.id)
        .join(TrialClass, ClassSchedule.trial_class_id == TrialClass.id)
    )
    if date_from:
        fu_stmt = fu_stmt.where(ClassSchedule.session_date >= date_from)
    if date_to:
        fu_stmt = fu_stmt.where(ClassSchedule.session_date <= date_to)
    if class_slug and class_slug.strip():
        fu_stmt = fu_stmt.where(TrialClass.slug == class_slug.strip().lower())

    fu_rows = db.execute(fu_stmt).scalars().all()
    fu_by_month: Dict[str, Dict[str, int]] = defaultdict(
        lambda: {"joined": 0, "thinking": 0, "not_interested": 0}
    )
    reasons_count: Dict[str, int] = defaultdict(int)
    for f in fu_rows:
        mk = f.booking.schedule.session_date.strftime("%Y-%m") if f.booking and f.booking.schedule else f.created_at.strftime("%Y-%m")
        if f.outcome in fu_by_month[mk]:
            fu_by_month[mk][f.outcome] += 1
        if f.outcome == FollowUpOutcome.NOT_INTERESTED.value:
            reason_key = (f.ai_reason_category or f.not_interested_reason or "other").strip().lower()
            reasons_count[reason_key] += 1

    def _rate(att: int, ns: int) -> float:
        d = att + ns
        return round((att / d) * 100, 1) if d > 0 else 0.0

    total_att = status_counts.get(BookingStatus.ATTENDED.value, 0)
    total_ns = status_counts.get(BookingStatus.NO_SHOW.value, 0)
    total_joined = sum(v["joined"] for v in by_class.values())

    classes_list = db.execute(select(TrialClass).order_by(TrialClass.id)).scalars().all()

    return {
        "filters": {
            "date_from": date_from.isoformat() if date_from else None,
            "date_to": date_to.isoformat() if date_to else None,
            "class_slug": class_slug or None,
        },
        "available_classes": [{"name": c.name, "slug": c.slug} for c in classes_list],
        "summary": {
            "total_bookings": len(bookings),
            "attended": total_att,
            "no_shows": total_ns,
            "cancelled": status_counts.get(BookingStatus.CANCELLED.value, 0),
            "joined": total_joined,
            "show_up_rate_pct": _rate(total_att, total_ns),
            "conversion_rate_pct": round((total_joined / total_att) * 100, 1) if total_att > 0 else 0.0,
            "waitlist_total": len(wl_rows),
        },
        "bookings_by_month": [
            {"month": k, **v} for k, v in sorted(by_month.items())
        ],
        "attendance_vs_no_show": [
            {"name": "Attended", "value": total_att},
            {"name": "No-Show", "value": total_ns},
            {"name": "Cancelled", "value": status_counts.get(BookingStatus.CANCELLED.value, 0)},
            {"name": "Confirmed", "value": status_counts.get(BookingStatus.CONFIRMED.value, 0)},
        ],
        "show_up_by_class": [
            {
                "class_name": k,
                "total": v["total"],
                "attended": v["attended"],
                "no_show": v["no_show"],
                "show_up_rate_pct": _rate(v["attended"], v["no_show"]),
            }
            for k, v in sorted(by_class.items())
        ],
        "conversion_by_class": [
            {
                "class_name": k,
                "attended": v["attended"],
                "joined": v["joined"],
                "conversion_rate_pct": round((v["joined"] / v["attended"]) * 100, 1) if v["attended"] > 0 else 0.0,
            }
            for k, v in sorted(by_class.items())
        ],
        "bookings_by_weekday": [
            {
                "weekday": WEEKDAY_NAMES[i],
                "total": by_weekday[i]["total"],
                "attended": by_weekday[i]["attended"],
                "no_show": by_weekday[i]["no_show"],
                "show_up_rate_pct": _rate(by_weekday[i]["attended"], by_weekday[i]["no_show"]),
            }
            for i in range(7)
        ],
        "bookings_by_time_of_day": [
            {
                "bucket": k,
                "total": v["total"],
                "show_up_rate_pct": _rate(v["attended"], v["no_show"]),
            }
            for k, v in by_time.items()
        ],
        "lead_time_analysis": [
            {
                "bucket": k,
                "total": v["total"],
                "attended": v["attended"],
                "no_show": v["no_show"],
                "show_up_rate_pct": _rate(v["attended"], v["no_show"]),
            }
            for k, v in by_lead.items()
        ],
        "waitlist_demand": [
            {"class_name": k, **v} for k, v in sorted(waitlist_by_class.items())
        ],
        "monthly_follow_up_outcomes": [
            {"month": k, **v} for k, v in sorted(fu_by_month.items())
        ],
        "not_joining_reasons": [
            {"reason": k.title(), "count": v}
            for k, v in sorted(reasons_count.items(), key=lambda item: item[1], reverse=True)
        ],
    }
