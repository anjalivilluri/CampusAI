from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional

from app.core.database import get_db
from app.core.security import verify_firebase_token
from app.services.gemini import GeminiService
from app.models.models import User

router = APIRouter(prefix="/coding", tags=["Coding Assistant"])

class CodeAssistSchema(BaseModel):
    code: str
    action: str  # explain, optimize, debug, generate_tests, complexity
    language: str

@router.post("/assist")
def assist_code(
    data: CodeAssistSchema,
    db: Session = Depends(get_db),
    firebase_user: dict = Depends(verify_firebase_token)
):
    uid = firebase_user["uid"]
    
    if not data.code.strip():
        raise HTTPException(status_code=400, detail="Code content cannot be empty.")
        
    result = GeminiService.coding_helper(
        action=data.action,
        code=data.code,
        language=data.language
    )
    
    # Award points to the user for practicing coding
    user = db.query(User).filter(User.firebase_uid == uid).first()
    if user:
        user.study_hours += 0.2  # Incremental study progress
        user.points += 50
        db.commit()
        
    return result
