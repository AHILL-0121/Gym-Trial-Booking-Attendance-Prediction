"""Phase 6 tests & evaluations for all six AI/ML intelligent features."""

from __future__ import annotations

from datetime import date, timedelta
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.session import SessionLocal
from app.main import app
from app.ml.chatbot import handle_chat_message, reset_chat_session
from app.ml.enquiry_extractor import extract_enquiry_fields
from app.ml.feedback_classifier import classify_feedback_note
from app.ml.no_show_model import train_and_evaluate
from app.models.entities import ActiveOffer, FollowUpRecord
from app.models.enums import FollowUpOutcome, MessageStatus


# ---------------------------------------------------------------------------
# Feature 1: Bilingual Chatbot (EN / TA / Tanglish) & Confirmation Safety
# ---------------------------------------------------------------------------

def test_chatbot_bilingual_lookup_and_no_unconfirmed_booking() -> None:
    db = SessionLocal()
    sid = "pytest-chat-1"
    reset_chat_session(sid)
    try:
        # English
        r_en = handle_chat_message(db, session_id=sid, message="Any yoga trial tomorrow morning?")
        assert r_en["stage"] == "choose_slot"
        assert len(r_en["slots"]) >= 1

        # Tanglish
        sid_tg = "pytest-chat-tg"
        reset_chat_session(sid_tg)
        r_tg = handle_chat_message(db, session_id=sid_tg, message="Naalai maalai Zumba irukka?")
        assert r_tg["language"] in ("ta-en", "ta")
        assert r_tg["stage"] == "choose_slot"

        # Tamil script
        sid_ta = "pytest-chat-ta"
        reset_chat_session(sid_ta)
        r_ta = handle_chat_message(db, session_id=sid_ta, message="நாளை காலை கார்டியோ trial கிடைக்குமா?")
        assert r_ta["language"] == "ta"
        assert r_ta["stage"] == "choose_slot"

        # Choose slot -> name -> mobile -> summary (MUST NOT book yet!) -> abort with 'no'
        s1 = handle_chat_message(db, session_id=sid, message="1")
        assert s1["stage"] == "collect_name"
        s2 = handle_chat_message(db, session_id=sid, message="Test Bot User")
        assert s2["stage"] == "collect_mobile"
        s3 = handle_chat_message(db, session_id=sid, message="9876543299")
        assert s3["stage"] == "confirm_booking"
        assert "booking_code" not in s3
        s4 = handle_chat_message(db, session_id=sid, message="no")
        assert s4["stage"] == "idle"
    finally:
        reset_chat_session(sid)
        db.close()


# ---------------------------------------------------------------------------
# Feature 2: Enquiry Extraction (>= 40 held-out, >= 80% class & day accuracy)
# ---------------------------------------------------------------------------

HELD_OUT_ENQUIRIES = [
    ("Any yoga trial tomorrow morning?", "Yoga", "tomorrow"),
    ("My wife and I want to try Zumba this weekend mornings only.", "Zumba", "this weekend"),
    ("Need a strength training slot on Monday evening.", "Strength Training", "Monday"),
    ("Looking for cardio workout Saturday morning.", "Cardio", "Saturday"),
    ("Can we join functional training on Friday evening?", "Functional Training", "Friday"),
    ("Do you have yoga classes Sunday morning?", "Yoga", "Sunday"),
    ("Interested in dumbbell and barbell strength session tomorrow evening.", "Strength Training", "tomorrow"),
    ("Two friends want Zumba dance class today evening.", "Zumba", "today"),
    ("HIIT cardio trial next week morning.", "Cardio", "next week"),
    ("Kettlebell functional training Tuesday morning.", "Functional Training", "Tuesday"),
    ("Naalai kaalai yoga trial irukka?", "Yoga", "tomorrow"),
    ("Indha weekend Zumba class book panna mudiyuma?", "Zumba", "this weekend"),
    ("நாளை மாலை கார்டியோ வகுப்பு இருக்கா?", "Cardio", "tomorrow"),
    ("Want to try yoga on Wednesday evening for stress relief.", "Yoga", "Wednesday"),
    ("Strength training Thursday morning for muscle gain.", "Strength Training", "Thursday"),
    ("Me and my friend need cardio today morning.", "Cardio", "today"),
    ("Functional circuit workout Saturday evening.", "Functional Training", "Saturday"),
    ("Zumba trial Sunday morning for weight loss.", "Zumba", "Sunday"),
    ("Weight training class Friday morning.", "Strength Training", "Friday"),
    ("Stretching and yoga tomorrow evening.", "Yoga", "tomorrow"),
    ("Treadmill cardio class Monday morning.", "Cardio", "Monday"),
    ("Aerobics and Zumba Thursday evening.", "Zumba", "Thursday"),
    ("Core functional training next week evening.", "Functional Training", "next week"),
    ("Power lifting strength trial Tuesday evening.", "Strength Training", "Tuesday"),
    ("Looking for yoga this weekend morning.", "Yoga", "this weekend"),
    ("Running stamina cardio Wednesday morning.", "Cardio", "Wednesday"),
    ("Dance fitness Zumba Friday evening.", "Zumba", "Friday"),
    ("TRX functional session Sunday evening.", "Functional Training", "Sunday"),
    ("Beginner strength workout Saturday morning.", "Strength Training", "Saturday"),
    ("Meditation and yoga Monday evening.", "Yoga", "Monday"),
    ("Cardio cycling trial Thursday morning.", "Cardio", "Thursday"),
    ("Naalai evening Zumba venum 2 per.", "Zumba", "tomorrow"),
    ("Innaiku morning strength training irukka?", "Strength Training", "today"),
    ("Any functional training tomorrow morning?", "Functional Training", "tomorrow"),
    ("Yoga trial Tuesday morning for back pain.", "Yoga", "Tuesday"),
    ("HIIT cardio this weekend evening.", "Cardio", "this weekend"),
    ("Couple of us want Zumba Wednesday evening.", "Zumba", "Wednesday"),
    ("Barbell strength next week morning.", "Strength Training", "next week"),
    ("Circuit training functional Thursday evening.", "Functional Training", "Thursday"),
    ("நாளை காலை யோகா trial கிடைக்குமா?", "Yoga", "tomorrow"),
]


def test_enquiry_extraction_held_out_accuracy() -> None:
    assert len(HELD_OUT_ENQUIRIES) >= 40
    class_correct = 0
    day_correct = 0
    for text, exp_cls, exp_day in HELD_OUT_ENQUIRIES:
        out = extract_enquiry_fields(text)
        if out["class_type"] == exp_cls:
            class_correct += 1
        if out["preferred_day"] == exp_day:
            day_correct += 1

    class_acc = class_correct / len(HELD_OUT_ENQUIRIES)
    day_acc = day_correct / len(HELD_OUT_ENQUIRIES)
    assert class_acc >= 0.80, f"Class accuracy {class_acc:.2%} below 80%"
    assert day_acc >= 0.80, f"Day accuracy {day_acc:.2%} below 80%"


# ---------------------------------------------------------------------------
# Feature 3: Chronological No-Show ML Model Evaluation vs Baseline
# ---------------------------------------------------------------------------

def test_no_show_ml_model_chronological_split_and_baseline() -> None:
    db = SessionLocal()
    try:
        report = train_and_evaluate(db)
        assert report["train_period"]["end"] < report["test_period"]["start"]
        assert report["train_period"]["rows"] >= 500
        assert report["test_period"]["rows"] >= 200
        ml = report["ml_model_metrics"]
        base = report["baseline_rule"]["metrics"]
        print(
            f"\n[NO-SHOW EVAL] ML recall={ml['recall']:.3f} precision={ml['precision']:.3f} "
            f"f1={ml['f1']:.3f} auc={ml['roc_auc']} | "
            f"Baseline recall={base['recall']:.3f} precision={base['precision']:.3f} f1={base['f1']:.3f}"
        )
        assert ml["recall"] >= 0.50
        assert ml["precision"] >= 0.30
        assert ml["f1"] > base["f1"]
        assert len(report["limitations"]) >= 3
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Feature 6: Feedback Classification (>= 38 / 50 labelled test notes)
# ---------------------------------------------------------------------------

LABELLED_NOTES = [
    ("Membership fee is too expensive for my budget", "price"),
    ("Cost is very high compared to nearby gym", "price"),
    ("Waiting for discount offer before annual plan", "price"),
    ("Monthly pricing feels steep right now", "price"),
    ("Personal training fees made it too costly", "price"),
    ("Cannot afford the quarterly rate currently", "price"),
    ("Please share a cheaper package or student offer", "price"),
    ("Price is slightly above my spending limit", "price"),
    ("Looking for affordable monthly charges", "price"),
    ("Fee structure is high for beginners", "price"),
    ("Evening batch clashes with my office shift timing", "timing"),
    ("Need an earlier 6 AM morning slot", "timing"),
    ("Weekend schedule does not suit my family commitments", "timing"),
    ("Traffic makes it hard to reach before 7 PM", "timing"),
    ("Late morning weekday hours are missing", "timing"),
    ("Work shift timing changed so evenings are busy", "timing"),
    ("Prefer a 8 PM slot instead of 6 PM", "timing"),
    ("Office hours overlap with trial schedule", "timing"),
    ("Morning timing is too early for my commute", "timing"),
    ("Could not match class timings with college hours", "timing"),
    ("Gym is 8 km far from my house", "distance"),
    ("Travel distance from work is too long", "distance"),
    ("Location is not near my neighbourhood", "distance"),
    ("Prefer a closer branch within walking distance", "distance"),
    ("Relocating to another area next month", "distance"),
    ("Daily commute takes 45 minutes each way", "distance"),
    ("Too far away compared to local studio", "distance"),
    ("Parking and travel route are inconvenient", "distance"),
    ("Home is far from this location", "distance"),
    ("Wanted a gym nearby my apartment", "distance"),
    ("Floor felt very crowded during peak evening", "crowding"),
    ("Had to wait long for dumbbells and machines", "crowding"),
    ("Cardio zone was too packed at 6:30 PM", "crowding"),
    ("Prefer quieter sessions with smaller batch size", "crowding"),
    ("Locker area was tight and full after Zumba", "crowding"),
    ("Too many people in the same class rush hour", "crowding"),
    ("Equipment waiting time is high during peak hours", "crowding"),
    ("Studio space feels overcrowded", "crowding"),
    ("Batch was packed and lacked breathing room", "crowding"),
    ("Peak hour crowd made workout stressful", "crowding"),
    ("Trainer moved too fast for a beginner", "trainer"),
    ("Wanted more posture correction from coach", "trainer"),
    ("Looking for a female trainer for evening classes", "trainer"),
    ("Instructor warm-up guidance was unclear", "trainer"),
    ("Expected more personalized trainer attention", "trainer"),
    ("Coach did not explain exercise form clearly", "trainer"),
    ("Need better goal tracking from my instructor", "trainer"),
    ("Trainer speed was too intense on day one", "trainer"),
    ("Hoped for friendlier beginner guidance from coach", "trainer"),
    ("Personal trainer style did not match my needs", "trainer"),
]


def test_feedback_classification_meets_38_of_50_target() -> None:
    assert len(LABELLED_NOTES) == 50
    correct = 0
    for note, expected in LABELLED_NOTES:
        pred, _conf, _kws = classify_feedback_note(note)
        if pred == expected:
            correct += 1
    assert correct >= 38, f"Expected >= 38/50 correct, got {correct}/50"


# ---------------------------------------------------------------------------
# Feature 4 & 5: Priority Calls + Follow-Up Draft Generation API Smoke
# ---------------------------------------------------------------------------

def test_ai_priority_calls_followup_draft_and_feedback_api() -> None:
    client = TestClient(app)
    assert client.post("/api/v1/auth/login", json={"email": "manager@apexpulse.local", "password": "Manager@123"}).status_code == 200

    # Priority calls
    pc = client.get("/api/v1/ai/priority-calls")
    assert pc.status_code == 200
    assert "risk_distribution" in pc.json()

    # Feedback analysis
    fa = client.get("/api/v1/ai/feedback/analysis")
    assert fa.status_code == 200
    assert fa.json()["total_notes_analyzed"] >= 100

    # Follow-up EN & TA draft generation using active offer only
    db = SessionLocal()
    try:
        thinking = db.execute(
            select(FollowUpRecord).where(FollowUpRecord.outcome == FollowUpOutcome.THINKING.value).limit(1)
        ).scalar_one()
        expired = db.execute(
            select(ActiveOffer).where(ActiveOffer.valid_until < date.today()).limit(1)
        ).scalar_one_or_none()
        fu_id = thinking.id
        exp_id = expired.id if expired else None
    finally:
        db.close()

    if exp_id is not None:
        assert client.post(
            f"/api/v1/ai/followups/{fu_id}/generate-draft",
            json={"language": "en", "offer_id": exp_id, "queue_to_outbox": False},
        ).status_code == 409

    en_draft = client.post(
        f"/api/v1/ai/followups/{fu_id}/generate-draft",
        json={"language": "en", "queue_to_outbox": True},
    )
    assert en_draft.status_code == 200
    assert en_draft.json()["outbox"]["status"] in (
        MessageStatus.PENDING_REVIEW.value,
        MessageStatus.SKIPPED_OPT_OUT.value,
    )

    ta_draft = client.post(
        f"/api/v1/ai/followups/{fu_id}/generate-draft",
        json={"language": "ta", "queue_to_outbox": False},
    )
    assert ta_draft.status_code == 200
    assert "வணக்கம்" in ta_draft.json()["draft_body"]
