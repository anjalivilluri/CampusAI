from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from datetime import datetime, timedelta, date
import json

from app.core.database import get_db
from app.core.security import verify_firebase_token
from app.models.models import User, ResumeAnalysis, InterviewSession, PlacementProgress

router = APIRouter(prefix="/analytics", tags=["Dashboard Analytics"])

@router.get("/dashboard")
def get_dashboard_analytics(
    db: Session = Depends(get_db),
    firebase_user: dict = Depends(verify_firebase_token)
):
    uid = firebase_user["uid"]
    
    # 1. Fetch User Base Metrics
    user = db.query(User).filter(User.firebase_uid == uid).first()
    if not user:
        raise HTTPException(status_code=404, detail="User profile not found")
        
    # 2. Fetch Placement Prep
    progress = db.query(PlacementProgress).filter(PlacementProgress.user_id == uid).first()
    mcq_correct = progress.mcq_correct if progress else 0
    mcq_total = progress.mcq_total if progress else 0
    coding_solved = progress.coding_solved if progress else 0
    topic_perf = json.loads(progress.topic_performance) if progress and progress.topic_performance else {}
    
    # 3. Fetch Resume Info
    resumes = db.query(ResumeAnalysis).filter(ResumeAnalysis.user_id == uid).all()
    total_resumes = len(resumes)
    latest_ats_score = resumes[0].ats_score if total_resumes > 0 else 0
    
    # 4. Fetch Interviews
    interviews = db.query(InterviewSession).filter(InterviewSession.user_id == uid).all()
    total_interviews = len(interviews)
    avg_interview_score = int(sum([i.score for i in interviews]) / total_interviews) if total_interviews > 0 else 0
    
    # 5. Leaderboard (top 5 users sorted by points)
    top_users = db.query(User).order_by(User.points.desc()).limit(5).all()
    leaderboard = [
        {
            "name": u.name or u.email.split("@")[0],
            "points": u.points,
            "streak": u.streak
        }
        for u in top_users
    ]
    
    # Add self to leaderboard if not in top 5
    is_in_top_5 = any(u.firebase_uid == uid for u in top_users)
    if not is_in_top_5:
        leaderboard.append({
            "name": user.name or user.email.split("@")[0],
            "points": user.points,
            "streak": user.streak,
            "is_current_user": True
        })
        
    # 6. Weekly study hours trend (mock data mapped dynamically relative to current weekday)
    # We populate some realistic daily study hours
    today = date.today()
    weekly_study = []
    days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    
    # Distribute user's total study hours logically across the current week
    base_hours = max(user.study_hours / 7.0, 0.2)
    for idx, day in enumerate(days):
        # Add slight variation based on day index
        daily_variation = (idx % 3) * 0.15 - 0.1
        hours = round(max(base_hours + daily_variation, 0.1), 2)
        weekly_study.append({"day": day, "hours": hours})
        
    # 7. Github-style Contribution Heatmap (recent 90 days grid)
    # Return array of { date: YYYY-MM-DD, count: 0-4 }
    heatmap = []
    start_date = today - timedelta(days=90)
    for i in range(91):
        d = start_date + timedelta(days=i)
        d_str = d.isoformat()
        
        # Determine score count
        count = 0
        if d_str == user.last_activity_date:
            count = 4  # Active today
        elif i % 7 == 0:
            count = random.randint(1, 3)
        elif i % 13 == 0:
            count = random.randint(2, 4)
            
        heatmap.append({"date": d_str, "count": count})
        
    return {
        "streak": user.streak,
        "points": user.points,
        "study_hours": round(user.study_hours, 1),
        "total_resumes": total_resumes,
        "latest_ats_score": latest_ats_score,
        "total_interviews": total_interviews,
        "avg_interview_score": avg_interview_score,
        "mcqs": {
            "correct": mcq_correct,
            "total": mcq_total,
            "success_rate": int((mcq_correct / mcq_total) * 100) if mcq_total > 0 else 0
        },
        "coding_solved": coding_solved,
        "topic_performance": topic_perf,
        "leaderboard": leaderboard,
        "weekly_study": weekly_study,
        "heatmap": heatmap
    }
