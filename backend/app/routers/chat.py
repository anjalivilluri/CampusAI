from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional, List
import json

from app.core.database import get_db
from app.core.security import verify_firebase_token
from app.models.models import ChatSession, ChatMessage, User
from app.services.gemini import GeminiService

router = APIRouter(prefix="/chat", tags=["AI Chat"])

class SessionCreateSchema(BaseModel):
    title: Optional[str] = "New Conversation"
    personality: Optional[str] = "general"

class RenameSessionSchema(BaseModel):
    title: str

class MessageSendSchema(BaseModel):
    session_id: str
    message: str
    attachments: Optional[List[dict]] = None  # [{name, type, url}]

@router.get("/sessions")
def list_sessions(
    db: Session = Depends(get_db),
    firebase_user: dict = Depends(verify_firebase_token)
):
    uid = firebase_user["uid"]
    sessions = db.query(ChatSession).filter(ChatSession.user_id == uid).order_by(ChatSession.pinned.desc(), ChatSession.created_at.desc()).all()
    
    return [
        {
            "id": s.id,
            "title": s.title,
            "personality": s.personality,
            "pinned": s.pinned,
            "created_at": s.created_at
        }
        for s in sessions
    ]

@router.post("/sessions")
def create_session(
    data: SessionCreateSchema,
    db: Session = Depends(get_db),
    firebase_user: dict = Depends(verify_firebase_token)
):
    uid = firebase_user["uid"]
    session = ChatSession(
        user_id=uid,
        title=data.title,
        personality=data.personality
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    
    return {
        "id": session.id,
        "title": session.title,
        "personality": session.personality,
        "pinned": session.pinned,
        "created_at": session.created_at
    }

@router.get("/sessions/{session_id}/messages")
def get_messages(
    session_id: str,
    db: Session = Depends(get_db),
    firebase_user: dict = Depends(verify_firebase_token)
):
    uid = firebase_user["uid"]
    session = db.query(ChatSession).filter(ChatSession.id == session_id, ChatSession.user_id == uid).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
        
    return [
        {
            "id": m.id,
            "role": m.role,
            "content": m.content,
            "attachments": json.loads(m.attachments) if m.attachments else None,
            "created_at": m.created_at
        }
        for m in session.messages
    ]

@router.put("/sessions/{session_id}/rename")
def rename_session(
    session_id: str,
    data: RenameSessionSchema,
    db: Session = Depends(get_db),
    firebase_user: dict = Depends(verify_firebase_token)
):
    uid = firebase_user["uid"]
    session = db.query(ChatSession).filter(ChatSession.id == session_id, ChatSession.user_id == uid).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
        
    session.title = data.title
    db.commit()
    return {"status": "success", "title": session.title}

@router.put("/sessions/{session_id}/pin")
def pin_session(
    session_id: str,
    db: Session = Depends(get_db),
    firebase_user: dict = Depends(verify_firebase_token)
):
    uid = firebase_user["uid"]
    session = db.query(ChatSession).filter(ChatSession.id == session_id, ChatSession.user_id == uid).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
        
    session.pinned = not session.pinned
    db.commit()
    return {"status": "success", "pinned": session.pinned}

@router.delete("/sessions/{session_id}")
def delete_session(
    session_id: str,
    db: Session = Depends(get_db),
    firebase_user: dict = Depends(verify_firebase_token)
):
    uid = firebase_user["uid"]
    session = db.query(ChatSession).filter(ChatSession.id == session_id, ChatSession.user_id == uid).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
        
    db.delete(session)
    db.commit()
    return {"status": "success"}

@router.post("/send")
def send_message(
    data: MessageSendSchema,
    db: Session = Depends(get_db),
    firebase_user: dict = Depends(verify_firebase_token)
):
    uid = firebase_user["uid"]
    session = db.query(ChatSession).filter(ChatSession.id == data.session_id, ChatSession.user_id == uid).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
        
    # Save User message
    user_msg = ChatMessage(
        session_id=data.session_id,
        role="user",
        content=data.message,
        attachments=json.dumps(data.attachments) if data.attachments else None
    )
    db.add(user_msg)
    
    # Retrieve recent messages (up to 10) for context
    history_messages = db.query(ChatMessage).filter(ChatMessage.session_id == data.session_id).order_by(ChatMessage.created_at.desc()).limit(10).all()
    history_messages.reverse()
    
    history_context = [
        {"role": m.role, "content": m.content}
        for m in history_messages[:-1] # Exclude the user message just added to prevent duplicate append
    ]
    
    # Generate response
    ai_response_text = GeminiService.generate_chat_response(
        message=data.message,
        history=history_context,
        personality=session.personality
    )
    
    # Save AI message
    ai_msg = ChatMessage(
        session_id=data.session_id,
        role="assistant",
        content=ai_response_text
    )
    db.add(ai_msg)
    
    # Update study analytics
    user = db.query(User).filter(User.firebase_uid == uid).first()
    if user:
        user.study_hours += 0.1  # Add small study micro-increment
        user.points += 10
        
    db.commit()
    db.refresh(ai_msg)
    
    # Auto-generate session title if it was default
    if session.title == "New Conversation":
        summary_prompt = f"Summarize this query in 3-5 words to use as a navigation title: '{data.message}'"
        session.title = GeminiService.generate_chat_response(summary_prompt, personality="general").strip().replace('"', '')[:30]
        db.commit()

    return {
        "user_message": {
            "id": user_msg.id,
            "role": user_msg.role,
            "content": user_msg.content,
            "attachments": data.attachments
        },
        "assistant_message": {
            "id": ai_msg.id,
            "role": ai_msg.role,
            "content": ai_msg.content
        },
        "session_title": session.title
    }
