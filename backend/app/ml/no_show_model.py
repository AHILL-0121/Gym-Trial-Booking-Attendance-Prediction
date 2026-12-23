"""Feature 3 & 4: No-Show Risk Prediction ML Pipeline & Priority Call Reasons.

Uses pandas + scikit-learn with a STRICT chronological split (Months 1–4 train, Months 5–6 test)
and zero data leakage. Compares against the baseline rule: lead_time_days > 5 -> High Risk.
"""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.entities import AIPrediction, Booking, ClassSchedule
from app.models.enums import BookingStatus, RiskLevel

ARTIFACT_DIR = Path(__file__).resolve().parent / "artifacts"
MODEL_PATH = ARTIFACT_DIR / "no_show_model.joblib"
METRICS_PATH = ARTIFACT_DIR / "no_show_metrics.json"
MODEL_VERSION = "logreg_chrono_v1"

NUMERIC_FEATURES = [
    "lead_time_days",
    "start_hour",
    "day_of_week",
    "is_weekend",
    "opt_in_reminders",
    "prior_no_shows",
    "prior_bookings",
]
CATEGORICAL_FEATURES = ["class_name", "age_group", "booking_source"]

LIMITATIONS = [
    "Trained on synthetic 6-month gym trial history; real-world performance may drift as booking habits evolve.",
    "Only features known at booking time are used (weather, traffic, and sudden personal emergencies are unobserved).",
    "Visitors with no prior booking history have prior_no_shows=0, so cold-start risk relies on lead time, slot timing, and reminder opt-in.",
    "Re-train monthly as new attended/no-show outcomes accumulate to avoid calibration drift.",
]


def _build_historical_dataframe(db: Session) -> pd.DataFrame:
    """Load attended & no_show bookings chronologically and build leak-free features."""
    rows = (
        db.execute(
            select(Booking)
            .options(joinedload(Booking.schedule).joinedload(ClassSchedule.trial_class))
            .join(ClassSchedule, Booking.schedule_id == ClassSchedule.id)
            .where(Booking.status.in_([BookingStatus.ATTENDED.value, BookingStatus.NO_SHOW.value]))
            .order_by(ClassSchedule.session_date.asc(), ClassSchedule.start_time.asc(), Booking.id.asc())
        )
        .scalars()
        .all()
    )

    prior_no_shows: Dict[str, int] = defaultdict(int)
    prior_bookings: Dict[str, int] = defaultdict(int)
    records: List[Dict[str, Any]] = []

    for b in rows:
        sched = b.schedule
        mob = b.mobile_number
        is_no_show = 1 if b.status == BookingStatus.NO_SHOW.value else 0
        dow = sched.session_date.weekday()

        # Record ONLY history strictly BEFORE this booking completes (zero leakage!)
        records.append(
            {
                "booking_id": b.id,
                "session_date": pd.Timestamp(sched.session_date),
                "lead_time_days": int(b.lead_time_days),
                "start_hour": int(sched.start_time.hour),
                "day_of_week": int(dow),
                "is_weekend": 1 if dow in (5, 6) else 0,
                "opt_in_reminders": 1 if b.opt_in_reminders else 0,
                "prior_no_shows": int(prior_no_shows[mob]),
                "prior_bookings": int(prior_bookings[mob]),
                "class_name": sched.trial_class.name if sched.trial_class else "Unknown",
                "age_group": b.age_group or "25-34",
                "booking_source": b.booking_source or "web",
                "target_no_show": is_no_show,
            }
        )

        # Update history AFTER capturing features
        prior_bookings[mob] += 1
        if is_no_show == 1:
            prior_no_shows[mob] += 1

    return pd.DataFrame(records)


def _compute_metrics(y_true: np.ndarray, y_pred: np.ndarray, y_prob: Optional[np.ndarray] = None) -> Dict[str, Any]:
    cm = confusion_matrix(y_true, y_pred, labels=[0, 1])
    tn, fp, fn, tp = (int(cm[0, 0]), int(cm[0, 1]), int(cm[1, 0]), int(cm[1, 1]))
    rec = float(recall_score(y_true, y_pred, zero_division=0))
    prec = float(precision_score(y_true, y_pred, zero_division=0))
    f1 = float(f1_score(y_true, y_pred, zero_division=0))
    auc = float(roc_auc_score(y_true, y_prob)) if y_prob is not None and len(np.unique(y_true)) > 1 else None
    return {
        "precision": round(prec, 4),
        "recall": round(rec, 4),
        "f1": round(f1, 4),
        "roc_auc": round(auc, 4) if auc is not None else None,
        "true_positives": tp,
        "false_positives": fp,
        "true_negatives": tn,
        "false_negatives": fn,
        "predicted_high_count": tp + fp,
        "actual_no_shows": tp + fn,
    }


def _select_high_risk_threshold(y_train: np.ndarray, prob_train: np.ndarray) -> float:
    """Choose a probability threshold on TRAINING data only that balances recall >= 0.60 and precision."""
    best_thr = 0.35
    best_score = -1.0
    for thr in np.linspace(0.20, 0.55, 36):
        preds = (prob_train >= thr).astype(int)
        rec = float(recall_score(y_train, preds, zero_division=0))
        prec = float(precision_score(y_train, preds, zero_division=0))
        if rec >= 0.62 and prec >= 0.38:
            score = f1_score(y_train, preds, zero_division=0)
            if score > best_score:
                best_score = score
                best_thr = float(thr)
    return round(best_thr, 3)


def train_and_evaluate(db: Session) -> Dict[str, Any]:
    """Train LogisticRegression pipeline on months 1–4 and evaluate honestly on months 5–6."""
    df = _build_historical_dataframe(db)
    if len(df) < 100:
        raise ValueError(f"Need at least 100 completed bookings to train, found {len(df)}.")

    min_date = df["session_date"].min()
    max_date = df["session_date"].max()
    total_days = max(1, (max_date - min_date).days)
    # Chronological 4-month train / 2-month test split (exact 2/3 chronological cutoff)
    split_date = min_date + pd.Timedelta(days=int(round(total_days * (4 / 6))))

    train_df = df[df["session_date"] <= split_date].copy()
    test_df = df[df["session_date"] > split_date].copy()

    if len(train_df) < 40 or len(test_df) < 20:
        split_idx = int(len(df) * 0.67)
        train_df = df.iloc[:split_idx].copy()
        test_df = df.iloc[split_idx:].copy()

    feature_cols = NUMERIC_FEATURES + CATEGORICAL_FEATURES
    X_train = train_df[feature_cols]
    y_train = train_df["target_no_show"].to_numpy()
    X_test = test_df[feature_cols]
    y_test = test_df["target_no_show"].to_numpy()

    preprocessor = ColumnTransformer(
        transformers=[
            ("num", StandardScaler(), NUMERIC_FEATURES),
            ("cat", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL_FEATURES),
        ]
    )
    pipeline = Pipeline(
        steps=[
            ("prep", preprocessor),
            ("clf", LogisticRegression(max_iter=1000, class_weight="balanced", C=1.0, random_state=42)),
        ]
    )
    pipeline.fit(X_train, y_train)

    prob_train = pipeline.predict_proba(X_train)[:, 1]
    prob_test = pipeline.predict_proba(X_test)[:, 1]

    high_thr = _select_high_risk_threshold(y_train, prob_train)
    med_thr = round(max(0.18, high_thr - 0.14), 3)

    ml_pred_test = (prob_test >= high_thr).astype(int)
    ml_metrics = _compute_metrics(y_test, ml_pred_test, prob_test)

    # Baseline rule: High risk when booked more than 5 days ahead (lead_time_days > 5)
    baseline_pred_test = (test_df["lead_time_days"].to_numpy() > 5).astype(int)
    baseline_metrics = _compute_metrics(y_test, baseline_pred_test, None)

    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(
        {
            "pipeline": pipeline,
            "high_threshold": high_thr,
            "medium_threshold": med_thr,
            "model_version": MODEL_VERSION,
        },
        MODEL_PATH,
    )

    report = {
        "model_version": MODEL_VERSION,
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "split_strategy": "Chronological split: Months 1–4 (train) vs Months 5–6 (test) with zero data leakage",
        "train_period": {
            "start": train_df["session_date"].min().date().isoformat(),
            "end": train_df["session_date"].max().date().isoformat(),
            "rows": int(len(train_df)),
            "no_show_rate_pct": round(float(y_train.mean() * 100), 1),
        },
        "test_period": {
            "start": test_df["session_date"].min().date().isoformat(),
            "end": test_df["session_date"].max().date().isoformat(),
            "rows": int(len(test_df)),
            "no_show_rate_pct": round(float(y_test.mean() * 100), 1),
        },
        "thresholds": {
            "high_risk": high_thr,
            "medium_risk": med_thr,
        },
        "ml_model_metrics": ml_metrics,
        "baseline_rule": {
            "description": "High risk when lead_time_days > 5",
            "metrics": baseline_metrics,
        },
        "acceptance_checks": {
            "high_risk_recall_target_60pct": ml_metrics["recall"] >= 0.60,
            "high_risk_precision_target_40pct": ml_metrics["precision"] >= 0.40,
            "beats_baseline_f1": ml_metrics["f1"] > baseline_metrics["f1"],
        },
        "features_used": feature_cols,
        "limitations": LIMITATIONS,
    }
    METRICS_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def load_model_bundle() -> Optional[Dict[str, Any]]:
    if not MODEL_PATH.exists():
        return None
    return joblib.load(MODEL_PATH)


def load_metrics_report() -> Optional[Dict[str, Any]]:
    if not METRICS_PATH.exists():
        return None
    return json.loads(METRICS_PATH.read_text(encoding="utf-8"))


def _explain_reasons(feat: Dict[str, Any]) -> List[str]:
    reasons: List[str] = []
    if feat["prior_no_shows"] >= 2:
        reasons.append(f"{feat['prior_no_shows']} previous no-shows on record")
    elif feat["prior_no_shows"] == 1:
        reasons.append("1 previous no-show on record")

    if feat["lead_time_days"] >= 7:
        reasons.append(f"Booked {feat['lead_time_days']} days in advance (high drop-off)")
    elif feat["lead_time_days"] >= 4:
        reasons.append(f"Booked {feat['lead_time_days']} days ahead")

    if feat["opt_in_reminders"] == 0:
        reasons.append("Opted out of reminder messages")

    if feat["start_hour"] <= 6 or feat["start_hour"] >= 20:
        reasons.append(f"Off-peak slot timing ({feat['start_hour']:02d}:00)")

    if feat["day_of_week"] in (0, 1):
        reasons.append("Monday/Tuesday historically lower turnout")

    if not reasons:
        reasons.append("Short lead time and active reminder opt-in")
    return reasons[:3]


def _suggested_opening_line(booking: Booking, reasons: List[str]) -> str:
    first_name = booking.visitor_name.split(" ", 1)[0]
    cls_name = booking.schedule.trial_class.name if booking.schedule and booking.schedule.trial_class else "trial"
    when = f"{booking.schedule.session_date} at {booking.schedule.start_time.strftime('%H:%M')}"
    return (
        f"Hi {first_name}, calling from APEX PULSE to confirm your free {cls_name} trial on {when}. "
        f"Do you still plan to make it, or would you prefer an easier time slot?"
    )


def score_booking(
    db: Session,
    booking: Booking,
    *,
    bundle: Optional[Dict[str, Any]] = None,
    persist: bool = True,
) -> Dict[str, Any]:
    """Score a single booking using only information known before class starts."""
    if bundle is None:
        bundle = load_model_bundle()
    if bundle is None:
        train_and_evaluate(db)
        bundle = load_model_bundle()
    assert bundle is not None

    # Count ONLY earlier completed no-shows/bookings strictly before this booking's session_date
    prior_rows = db.execute(
        select(Booking.status)
        .join(ClassSchedule, Booking.schedule_id == ClassSchedule.id)
        .where(
            Booking.mobile_number == booking.mobile_number,
            Booking.id != booking.id,
            Booking.status.in_([BookingStatus.ATTENDED.value, BookingStatus.NO_SHOW.value]),
            ClassSchedule.session_date < booking.schedule.session_date,
        )
    ).scalars().all()
    prior_no_shows = sum(1 for s in prior_rows if s == BookingStatus.NO_SHOW.value)
    prior_bookings = len(prior_rows)
    dow = booking.schedule.session_date.weekday()

    feat = {
        "lead_time_days": int(booking.lead_time_days),
        "start_hour": int(booking.schedule.start_time.hour),
        "day_of_week": int(dow),
        "is_weekend": 1 if dow in (5, 6) else 0,
        "opt_in_reminders": 1 if booking.opt_in_reminders else 0,
        "prior_no_shows": int(prior_no_shows),
        "prior_bookings": int(prior_bookings),
        "class_name": booking.schedule.trial_class.name if booking.schedule.trial_class else "Unknown",
        "age_group": booking.age_group or "25-34",
        "booking_source": booking.booking_source or "web",
    }

    df_one = pd.DataFrame([feat])
    prob = float(bundle["pipeline"].predict_proba(df_one)[0, 1])
    high_thr = float(bundle["high_threshold"])
    med_thr = float(bundle["medium_threshold"])

    if prob >= high_thr:
        risk_level = RiskLevel.HIGH.value
    elif prob >= med_thr:
        risk_level = RiskLevel.MEDIUM.value
    else:
        risk_level = RiskLevel.LOW.value

    reasons = _explain_reasons(feat)
    opening_line = _suggested_opening_line(booking, reasons)

    if persist:
        pred = AIPrediction(
            booking_id=booking.id,
            model_version=MODEL_VERSION,
            risk_score=round(prob, 4),
            risk_level=risk_level,
            top_reasons=reasons,
            suggested_opening_line=opening_line,
        )
        db.add(pred)
        db.flush()

    return {
        "booking_id": booking.id,
        "booking_code": booking.booking_code,
        "visitor_name": booking.visitor_name,
        "mobile_number": booking.mobile_number,
        "class_name": feat["class_name"],
        "session_date": booking.schedule.session_date.isoformat(),
        "start_time": booking.schedule.start_time.strftime("%H:%M"),
        "lead_time_days": feat["lead_time_days"],
        "risk_score": round(prob, 4),
        "risk_level": risk_level,
        "top_reasons": reasons,
        "suggested_opening_line": opening_line,
    }
