"""AI/ML API endpoints implementing all six Problem Statement No. 18 intelligent features."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import require_roles
from app.db.session import get_db
from app.ml.chatbot import handle_chat_message, reset_chat_session
from app.ml.enquiry_extractor import extract_enquiry_fields, suggest_slots_for_enquiry
from app.ml.feedback_classifier import VALID_CATEGORIES, anonymize_note, classify_feedback_note
from app.ml.followup_generator import generate_followup_draft
from app.ml.no_show_model import (
    load_metrics_report,
    load_model_bundle,
    score_booking,
    train_and_evaluate,
)
from app.models.entities import (
    ActiveOffer,
    AuditLog,
    Booking,
    BookingHistory,
    ClassSchedule,
    EnquiryRecord,
    FollowUpRecord,
    User,
)
from app.models.enums import BookingStatus, FollowUpOutcome, MessageType, RoleName
from app.services.audit import log_audit_event
from app.services.outbox import prepare_outbox_message

router = APIRouter(prefix="/ai", tags=["AI/ML Intelligence"])


# ---------------------------------------------------------------------------
# Feature 1: Bilingual Booking Chatbot (English, Tamil, Tanglish)
# ---------------------------------------------------------------------------

class ChatRequest(BaseModel):
    session_id: str = Field(min_length=2, max_length=80)
    message: str = Field(min_length=1, max_length=800)


class ChatResetRequest(BaseModel):
    session_id: str = Field(min_length=2, max_length=80)


@router.post("/chat", summary="Bilingual booking assistant (English / Tamil / Tanglish)")
def chat_endpoint(payload: ChatRequest, db: Session = Depends(get_db)) -> dict:
    return handle_chat_message(db, session_id=payload.session_id.strip(), message=payload.message)


@router.post("/chat/reset", summary="Reset a visitor chatbot conversation session")
def chat_reset_endpoint(payload: ChatResetRequest) -> dict:
    reset_chat_session(payload.session_id.strip())
    return {"message": "Conversation reset."}


# ---------------------------------------------------------------------------
# Feature 2: Enquiry Information Extraction
# ---------------------------------------------------------------------------

class EnquiryExtractRequest(BaseModel):
    raw_text: str = Field(min_length=3, max_length=1000)


@router.post("/enquiries/extract", summary="Extract structured fields from free-text enquiry & suggest live slots")
def extract_enquiry(
    payload: EnquiryExtractRequest,
    actor: User = Depends(require_roles(RoleName.FRONT_DESK, RoleName.MANAGER)),
    db: Session = Depends(get_db),
) -> dict:
    extracted = extract_enquiry_fields(payload.raw_text)
    suggestions = suggest_slots_for_enquiry(db, extracted, limit=5)

    record = EnquiryRecord(
        raw_text=extracted["raw_text"],
        detected_language=extracted["detected_language"],
        extracted_class_type=extracted["class_type"],
        extracted_party_size=extracted["party_size"],
        extracted_preferred_day=extracted["preferred_day"],
        extracted_preferred_time=extracted["preferred_time"],
        extracted_fitness_goal=extracted["fitness_goal"],
        suggested_schedule_ids=[s["id"] for s in suggestions],
        created_by_user_id=actor.id,
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    return {
        "enquiry_id": record.id,
        "extracted": extracted,
        "suggested_slots": [
            {
                "id": s["id"],
                "class_name": s["class_name"],
                "trainer_name": s["trainer_name"],
                "session_date": s["session_date"].isoformat(),
                "start_time": s["start_time"],
                "end_time": s["end_time"],
                "available_places": s["available_places"],
            }
            for s in suggestions
        ],
    }


@router.get("/enquiries/recent", summary="List recent enquiry extraction records")
def recent_enquiries(
    limit: int = Query(default=20, ge=1, le=100),
    _actor: User = Depends(require_roles(RoleName.FRONT_DESK, RoleName.MANAGER)),
    db: Session = Depends(get_db),
) -> List[dict]:
    rows = db.execute(
        select(EnquiryRecord).order_by(EnquiryRecord.created_at.desc(), EnquiryRecord.id.desc()).limit(limit)
    ).scalars().all()
    return [
        {
            "id": r.id,
            "raw_text": r.raw_text,
            "detected_language": r.detected_language,
            "class_type": r.extracted_class_type,
            "party_size": r.extracted_party_size,
            "preferred_day": r.extracted_preferred_day,
            "preferred_time": r.extracted_preferred_time,
            "fitness_goal": r.extracted_fitness_goal,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


# ---------------------------------------------------------------------------
# Feature 3: No-Show Risk Prediction ML Model
# ---------------------------------------------------------------------------

@router.post("/no-show/train", summary="Train & evaluate chronological no-show ML model vs baseline (Manager)")
def train_no_show(
    manager: User = Depends(require_roles(RoleName.MANAGER)),
    db: Session = Depends(get_db),
) -> dict:
    report = train_and_evaluate(db)
    log_audit_event(
        db,
        action="ai.no_show_model_trained",
        entity_type="ml_model",
        entity_id=report["model_version"],
        actor=manager,
        details={
            "recall": report["ml_model_metrics"]["recall"],
            "precision": report["ml_model_metrics"]["precision"],
            "f1": report["ml_model_metrics"]["f1"],
        },
    )
    return report


@router.get("/no-show/metrics", summary="Return real evaluation metrics & baseline comparison")
def get_no_show_metrics(
    _actor: User = Depends(require_roles(RoleName.FRONT_DESK, RoleName.MANAGER)),
    db: Session = Depends(get_db),
) -> dict:
    report = load_metrics_report()
    if report is None:
        report = train_and_evaluate(db)
    return report


# ---------------------------------------------------------------------------
# Feature 4: Who To Call First (Priority Calling List)
# ---------------------------------------------------------------------------

class CallLogRequest(BaseModel):
    result: str = Field(min_length=2, max_length=120)
    notes: str = Field(default="", max_length=500)


@router.get("/priority-calls", summary="Today & tomorrow high-risk bookings prioritized for calling")
def priority_calling_list(
    include_all_risks: bool = Query(default=True),
    _actor: User = Depends(require_roles(RoleName.FRONT_DESK, RoleName.MANAGER)),
    db: Session = Depends(get_db),
) -> dict:
    bundle = load_model_bundle()
    if bundle is None:
        train_and_evaluate(db)
        bundle = load_model_bundle()

    today = date.today()
    tomorrow = today + timedelta(days=1)
    # Include next 7 days fallback if today/tomorrow has few upcoming confirmed trials
    end_date = tomorrow

    rows = db.execute(
        select(Booking)
        .options(
            joinedload(Booking.schedule).joinedload(ClassSchedule.trial_class),
            joinedload(Booking.schedule).joinedload(ClassSchedule.trainer),
        )
        .join(ClassSchedule, Booking.schedule_id == ClassSchedule.id)
        .where(
            Booking.status == BookingStatus.CONFIRMED.value,
            ClassSchedule.session_date >= today,
            ClassSchedule.session_date <= end_date,
        )
        .order_by(ClassSchedule.session_date.asc(), ClassSchedule.start_time.asc())
    ).scalars().all()

    # Recent call outcomes from audit_logs
    call_logs = db.execute(
        select(AuditLog)
        .where(AuditLog.action == "ai.priority_call_logged")
        .order_by(AuditLog.created_at.desc())
        .limit(200)
    ).scalars().all()
    latest_call_by_code: Dict[str, dict] = {}
    for lg in call_logs:
        if lg.entity_id and lg.entity_id not in latest_call_by_code:
            latest_call_by_code[lg.entity_id] = {
                "result": (lg.details or {}).get("result"),
                "notes": (lg.details or {}).get("notes"),
                "logged_at": lg.created_at.isoformat(),
            }

    scored: List[dict] = []
    risk_dist = {"high": 0, "medium": 0, "low": 0}
    for b in rows:
        item = score_booking(db, b, bundle=bundle, persist=False)
        risk_dist[item["risk_level"]] += 1
        item["last_call"] = latest_call_by_code.get(item["booking_code"])
        if include_all_risks or item["risk_level"] == "high":
            scored.append(item)

    scored.sort(key=lambda x: x["risk_score"], reverse=True)
    return {
        "window": f"{today.isoformat()} to {end_date.isoformat()}",
        "risk_distribution": risk_dist,
        "high_risk_count": risk_dist["high"],
        "items": scored,
    }


@router.post("/priority-calls/{booking_code}/log-call", summary="Record front-desk call outcome for a visitor")
def log_priority_call(
    booking_code: str,
    payload: CallLogRequest,
    actor: User = Depends(require_roles(RoleName.FRONT_DESK, RoleName.MANAGER)),
    db: Session = Depends(get_db),
) -> dict:
    code = booking_code.strip().upper()
    booking = db.execute(select(Booking).where(Booking.booking_code == code)).scalar_one_or_none()
    if booking is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking code not found.")

    db.add(
        BookingHistory(
            booking_id=booking.id,
            from_status=booking.status,
            to_status=booking.status,
            changed_by_user_id=actor.id,
            note=f"Priority call logged by {actor.full_name}: {payload.result}. {payload.notes}".strip(),
        )
    )
    log_audit_event(
        db,
        action="ai.priority_call_logged",
        entity_type="booking",
        entity_id=booking.booking_code,
        actor=actor,
        details={"result": payload.result.strip(), "notes": payload.notes.strip()},
        commit=False,
    )
    db.commit()
    return {"message": f"Call outcome logged for {booking.booking_code}.", "result": payload.result}


# ---------------------------------------------------------------------------
# Feature 5: Personalized Post-Trial Follow-Up Drafts (EN & TA)
# ---------------------------------------------------------------------------

class GenerateDraftRequest(BaseModel):
    language: str = Field(default="en", pattern="^(en|ta)$")
    offer_id: Optional[int] = Field(default=None, gt=0)
    queue_to_outbox: bool = True


@router.post(
    "/followups/{followup_id}/generate-draft",
    summary="Generate personalized EN/TA follow-up draft using only active manager-approved offers",
)
def generate_ai_followup_draft(
    followup_id: int,
    payload: GenerateDraftRequest,
    actor: User = Depends(require_roles(RoleName.FRONT_DESK, RoleName.MANAGER)),
    db: Session = Depends(get_db),
) -> dict:
    rec = db.execute(
        select(FollowUpRecord)
        .options(joinedload(FollowUpRecord.booking).joinedload(Booking.schedule).joinedload(ClassSchedule.trial_class))
        .where(FollowUpRecord.id == followup_id)
    ).scalar_one_or_none()
    if rec is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Follow-up record not found.")

    today = date.today()
    offer: Optional[ActiveOffer] = None
    if payload.offer_id is not None:
        candidate = db.execute(select(ActiveOffer).where(ActiveOffer.id == payload.offer_id)).scalar_one_or_none()
        if candidate is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Offer not found.")
        if not candidate.is_active or not (candidate.valid_from <= today <= candidate.valid_until):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Expired or inactive offers cannot be included in AI follow-up drafts.",
            )
        offer = candidate
    else:
        # Automatically pick the first currently active & valid offer if one exists
        offer = db.execute(
            select(ActiveOffer)
            .where(
                ActiveOffer.is_active.is_(True),
                ActiveOffer.valid_from <= today,
                ActiveOffer.valid_until >= today,
            )
            .order_by(ActiveOffer.valid_until.asc())
            .limit(1)
        ).scalar_one_or_none()

    draft_text = generate_followup_draft(
        booking=rec.booking,
        followup=rec,
        active_offer=offer,
        language=payload.language,
    )
    rec.ai_draft_message = draft_text
    if offer is not None:
        rec.offer_id = offer.id

    outbox_info = None
    if payload.queue_to_outbox:
        entry, created = prepare_outbox_message(
            db,
            booking=rec.booking,
            recipient_mobile=rec.booking.mobile_number,
            recipient_name=rec.booking.visitor_name,
            opt_in_reminders=rec.booking.opt_in_reminders,
            message_type=MessageType.POST_TRIAL_FOLLOWUP,
            dedupe_key=f"ai_followup:{rec.id}:{payload.language}",
            draft_body=draft_text,
            scheduled_for=datetime.now(timezone.utc),
        )
        outbox_info = {"outbox_id": entry.id, "status": entry.status, "created_new": created}

    log_audit_event(
        db,
        action="ai.followup_draft_generated",
        entity_type="follow_up_record",
        entity_id=str(rec.id),
        actor=actor,
        details={"language": payload.language, "offer_id": offer.id if offer else None},
        commit=False,
    )
    db.commit()
    return {
        "followup_id": rec.id,
        "language": payload.language,
        "offer_used": offer.title if offer else None,
        "draft_body": draft_text,
        "outbox": outbox_info,
    }


# ---------------------------------------------------------------------------
# Feature 6: Why People Don't Join (Feedback Classification)
# ---------------------------------------------------------------------------

class ClassifyNoteRequest(BaseModel):
    note: str = Field(min_length=2, max_length=1200)


class CorrectCategoryRequest(BaseModel):
    category: str = Field(min_length=3, max_length=30)


@router.post("/feedback/classify", summary="Classify a single feedback note into Price/Timing/Distance/Crowding/Trainer")
def classify_single_feedback(payload: ClassifyNoteRequest) -> dict:
    category, confidence, keywords = classify_feedback_note(payload.note)
    return {
        "note": anonymize_note(payload.note),
        "category": category,
        "confidence": confidence,
        "matched_keywords": keywords,
    }


@router.get("/feedback/analysis", summary="Analyze all not-interested follow-up notes with trends and examples")
def feedback_analysis(
    _actor: User = Depends(require_roles(RoleName.FRONT_DESK, RoleName.MANAGER)),
    db: Session = Depends(get_db),
) -> dict:
    rows = db.execute(
        select(FollowUpRecord)
        .options(joinedload(FollowUpRecord.booking).joinedload(Booking.schedule))
        .where(FollowUpRecord.outcome == FollowUpOutcome.NOT_INTERESTED.value)
        .order_by(FollowUpRecord.created_at.desc())
    ).scalars().all()

    counts: Dict[str, int] = {c: 0 for c in VALID_CATEGORIES}
    counts["other"] = 0
    monthly: Dict[str, Dict[str, int]] = defaultdict(lambda: {c: 0 for c in VALID_CATEGORIES})
    examples: Dict[str, List[dict]] = defaultdict(list)

    for rec in rows:
        cat = rec.ai_reason_category
        if not cat or cat not in counts:
            cat, _, _ = classify_feedback_note(rec.notes or rec.not_interested_reason or "")
        counts[cat] = counts.get(cat, 0) + 1

        month_key = rec.booking.schedule.session_date.strftime("%Y-%m") if rec.booking and rec.booking.schedule else rec.created_at.strftime("%Y-%m")
        if cat in VALID_CATEGORIES:
            monthly[month_key][cat] += 1

        if len(examples[cat]) < 3 and rec.notes:
            examples[cat].append(
                {
                    "followup_id": rec.id,
                    "note": anonymize_note(rec.notes),
                }
            )

    sorted_reasons = sorted(
        [{"category": k, "count": v} for k, v in counts.items() if v > 0],
        key=lambda x: x["count"],
        reverse=True,
    )
    monthly_trends = [
        {"month": mk, **vals} for mk, vals in sorted(monthly.items())
    ]
    return {
        "total_notes_analyzed": len(rows),
        "category_counts": counts,
        "top_reasons": sorted_reasons,
        "monthly_trends": monthly_trends,
        "representative_examples": examples,
    }


@router.patch("/feedback/{followup_id}/correct", summary="Manually correct a feedback note classification")
def correct_feedback_classification(
    followup_id: int,
    payload: CorrectCategoryRequest,
    actor: User = Depends(require_roles(RoleName.FRONT_DESK, RoleName.MANAGER)),
    db: Session = Depends(get_db),
) -> dict:
    cat = payload.category.strip().lower()
    if cat not in (*VALID_CATEGORIES, "other"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Category must be one of: {', '.join((*VALID_CATEGORIES, 'other'))}.",
        )
    rec = db.execute(select(FollowUpRecord).where(FollowUpRecord.id == followup_id)).scalar_one_or_none()
    if rec is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Follow-up record not found.")

    old_cat = rec.ai_reason_category
    rec.ai_reason_category = cat
    log_audit_event(
        db,
        action="ai.feedback_classification_corrected",
        entity_type="follow_up_record",
        entity_id=str(rec.id),
        actor=actor,
        details={"old_category": old_cat, "new_category": cat},
        commit=False,
    )
    db.commit()
    return {"message": f"Updated classification from '{old_cat}' to '{cat}'.", "followup_id": rec.id, "category": cat}
