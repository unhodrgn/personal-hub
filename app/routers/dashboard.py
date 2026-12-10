from datetime import date, timedelta
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_user
from app.models import StudyLog, FitnessLog
from app.schemas import StudyLogIn, StudyLogOut, FitnessLogIn, FitnessLogOut

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


# ---------- Study ----------
@router.get("/study", response_model=List[StudyLogOut], dependencies=[Depends(require_user)])
def list_study(db: Session = Depends(get_db), days: int = Query(30, ge=1, le=365)):
    since = date.today() - timedelta(days=days - 1)
    return (
        db.query(StudyLog)
        .filter(StudyLog.log_date >= since)
        .order_by(StudyLog.log_date.desc(), StudyLog.id.desc())
        .all()
    )


@router.post("/study", response_model=StudyLogOut, dependencies=[Depends(require_user)])
def create_study(payload: StudyLogIn, db: Session = Depends(get_db)):
    log = StudyLog(**payload.model_dump())
    db.add(log)
    db.commit()
    db.refresh(log)
    return log


@router.delete("/study/{log_id}", dependencies=[Depends(require_user)])
def delete_study(log_id: int, db: Session = Depends(get_db)):
    log = db.get(StudyLog, log_id)
    if not log:
        raise HTTPException(404, "Log not found")
    db.delete(log)
    db.commit()
    return {"ok": True}


# ---------- Fitness ----------
@router.get("/fitness", response_model=List[FitnessLogOut], dependencies=[Depends(require_user)])
def list_fitness(db: Session = Depends(get_db), days: int = Query(30, ge=1, le=365)):
    since = date.today() - timedelta(days=days - 1)
    return (
        db.query(FitnessLog)
        .filter(FitnessLog.log_date >= since)
        .order_by(FitnessLog.log_date.desc(), FitnessLog.id.desc())
        .all()
    )


@router.post("/fitness", response_model=FitnessLogOut, dependencies=[Depends(require_user)])
def create_fitness(payload: FitnessLogIn, db: Session = Depends(get_db)):
    log = FitnessLog(**payload.model_dump())
    db.add(log)
    db.commit()
    db.refresh(log)
    return log


@router.delete("/fitness/{log_id}", dependencies=[Depends(require_user)])
def delete_fitness(log_id: int, db: Session = Depends(get_db)):
    log = db.get(FitnessLog, log_id)
    if not log:
        raise HTTPException(404, "Log not found")
    db.delete(log)
    db.commit()
    return {"ok": True}


# ---------- Stats ----------
@router.get("/stats", dependencies=[Depends(require_user)])
def stats(db: Session = Depends(get_db), days: int = Query(7, ge=1, le=90)):
    since = date.today() - timedelta(days=days - 1)

    study_total = (
        db.query(func.coalesce(func.sum(StudyLog.duration_minutes), 0))
        .filter(StudyLog.log_date >= since)
        .scalar()
    )
    study_by_subject = dict(
        db.query(StudyLog.subject, func.sum(StudyLog.duration_minutes))
        .filter(StudyLog.log_date >= since)
        .group_by(StudyLog.subject)
        .all()
    )

    fitness_total = (
        db.query(func.coalesce(func.sum(FitnessLog.duration_minutes), 0))
        .filter(FitnessLog.log_date >= since)
        .scalar()
    )
    fitness_by_activity = dict(
        db.query(FitnessLog.activity, func.sum(FitnessLog.duration_minutes))
        .filter(FitnessLog.log_date >= since)
        .group_by(FitnessLog.activity)
        .all()
    )

    return {
        "days": days,
        "study_total_minutes": int(study_total or 0),
        "study_by_subject": {k: int(v) for k, v in study_by_subject.items()},
        "fitness_total_minutes": int(fitness_total or 0),
        "fitness_by_activity": {k: int(v) for k, v in fitness_by_activity.items()},
    }
