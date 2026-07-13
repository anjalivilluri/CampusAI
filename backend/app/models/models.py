from sqlalchemy import Column, String, Integer, Float, Boolean, DateTime, ForeignKey, Text
from sqlalchemy.orm import relationship
from datetime import datetime
import uuid
from app.core.database import Base

class User(Base):
    __tablename__ = "users"

    firebase_uid = Column(String, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    name = Column(String, nullable=True)
    role = Column(String, default="student")  # student, admin
    
    # Dashboard Analytics and Streaks
    streak = Column(Integer, default=0)
    last_activity_date = Column(String, nullable=True)  # YYYY-MM-DD format
    study_hours = Column(Float, default=0.0)
    points = Column(Integer, default=0)  # Gamification score
    
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    chats = relationship("ChatSession", back_populates="user", cascade="all, delete-orphan")
    resumes = relationship("ResumeAnalysis", back_populates="user", cascade="all, delete-orphan")
    interviews = relationship("InterviewSession", back_populates="user", cascade="all, delete-orphan")
    roadmaps = relationship("Roadmap", back_populates="user", cascade="all, delete-orphan")
    progress = relationship("PlacementProgress", uselist=False, back_populates="user", cascade="all, delete-orphan")


class ChatSession(Base):
    __tablename__ = "chat_sessions"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String, ForeignKey("users.firebase_uid"), nullable=False)
    title = Column(String, default="New Conversation")
    personality = Column(String, default="general")  # general, dsa, resume_coach, mock_interviewer, project_guide
    pinned = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    user = relationship("User", back_populates="chats")
    messages = relationship("ChatMessage", back_populates="session", cascade="all, delete-orphan", order_by="ChatMessage.created_at")


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    session_id = Column(String, ForeignKey("chat_sessions.id"), nullable=False)
    role = Column(String, nullable=False)  # user, assistant
    content = Column(Text, nullable=False)
    attachments = Column(Text, nullable=True)  # JSON string containing file info/URLs
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    session = relationship("ChatSession", back_populates="messages")


class ResumeAnalysis(Base):
    __tablename__ = "resume_analyses"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    user_id = Column(String, ForeignKey("users.firebase_uid"), nullable=False)
    filename = Column(String, nullable=False)
    
    # Analytics results (JSON strings for storage efficiency)
    ats_score = Column(Integer, default=0)
    extracted_skills = Column(Text, nullable=True)       # JSON List
    strengths = Column(Text, nullable=True)              # JSON List
    weaknesses = Column(Text, nullable=True)             # JSON List
    missing_skills = Column(Text, nullable=True)         # JSON List
    improvement_suggestions = Column(Text, nullable=True)# JSON List
    project_recommendations = Column(Text, nullable=True)# JSON List
    
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    user = relationship("User", back_populates="resumes")


class InterviewSession(Base):
    __tablename__ = "interview_sessions"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String, ForeignKey("users.firebase_uid"), nullable=False)
    domain = Column(String, nullable=False)  # Python, DBMS, OS, Networks, HR, etc.
    score = Column(Integer, default=0)
    
    # Multi-dimensional evaluation results (JSON string)
    evaluation_metrics = Column(Text, nullable=True)   # JSON: {tech: X, confidence: Y, communication: Z}
    feedback = Column(Text, nullable=True)             # Detailed writeup
    questions_answers = Column(Text, nullable=True)    # JSON dialogue history: [{"q": "...", "a": "..."}]
    
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    user = relationship("User", back_populates="interviews")


class Roadmap(Base):
    __tablename__ = "roadmaps"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    user_id = Column(String, ForeignKey("users.firebase_uid"), nullable=False)
    title = Column(String, nullable=False)  # e.g., "Full-Stack Web Dev Path"
    
    # Interactive node tree stored as JSON
    nodes = Column(Text, nullable=False)                # JSON representation of nodes
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    user = relationship("User", back_populates="roadmaps")


class PlacementProgress(Base):
    __tablename__ = "placement_progress"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    user_id = Column(String, ForeignKey("users.firebase_uid"), unique=True, nullable=False)
    
    mcq_correct = Column(Integer, default=0)
    mcq_total = Column(Integer, default=0)
    coding_solved = Column(Integer, default=0)
    
    # JSON breakdown of weak/strong topics, e.g. {"OS": {"total": 5, "correct": 2}}
    topic_performance = Column(Text, nullable=True) 

    # Relationships
    user = relationship("User", back_populates="progress")
