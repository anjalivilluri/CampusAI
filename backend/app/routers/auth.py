from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from datetime import datetime, date
import json

from app.core.database import get_db
from app.core.security import verify_firebase_token
from app.models.models import User, PlacementProgress

router = APIRouter(prefix="/auth", tags=["Authentication"])

@router.post("/me")
@router.get("/me")
def get_or_create_user(
    db: Session = Depends(get_db),
    firebase_user: dict = Depends(verify_firebase_token)
):
    uid = firebase_user["uid"]
    email = firebase_user["email"]
    name = firebase_user["name"]
    
    # Check if user already exists
    user = db.query(User).filter(User.firebase_uid == uid).first()
    
    today_str = date.today().isoformat()
    
    if not user:
        # Create a new user profile
        user = User(
            firebase_uid=uid,
            email=email,
            name=name,
            role="student",
            streak=1,
            last_activity_date=today_str,
            study_hours=0.5, # Start with half an hour for signing up
            points=100      # Welcome points
        )
        db.add(user)
        
        # Initialize placement progress details
        progress = PlacementProgress(
            user_id=uid,
            mcq_correct=0,
            mcq_total=0,
            coding_solved=0,
            topic_performance=json.dumps({
                "Data Structures": {"total": 0, "correct": 0},
                "Operating Systems": {"total": 0, "correct": 0},
                "DBMS": {"total": 0, "correct": 0},
                "Computer Networks": {"total": 0, "correct": 0}
            })
        )
        db.add(progress)
        db.commit()
        db.refresh(user)
    else:
        # Update streak
        last_active = user.last_activity_date
        if last_active != today_str:
            if last_active:
                try:
                    last_date = datetime.strptime(last_active, "%Y-%m-%d").date()
                    delta = date.today() - last_date
                    if delta.days == 1:
                        # Consecutive day login!
                        user.streak += 1
                        user.points += 50  # Streak points
                    elif delta.days > 1:
                        # Streak broken!
                        user.streak = 1
                except Exception:
                    user.streak = 1
            else:
                user.streak = 1
            
            user.last_activity_date = today_str
            db.commit()
            db.refresh(user)
            
    return {
        "uid": user.firebase_uid,
        "email": user.email,
        "name": user.name,
        "role": user.role,
        "streak": user.streak,
        "points": user.points,
        "study_hours": user.study_hours,
        "last_activity_date": user.last_activity_date
    }
