from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import List, Dict
import json
import random

from app.core.database import get_db
from app.core.security import verify_firebase_token
from app.models.models import PlacementProgress, User
from app.services.gemini import GeminiService

router = APIRouter(prefix="/prep", tags=["Placement Preparation"])

class SubmitScoreSchema(BaseModel):
    mcq_correct: int
    mcq_total: int
    topic: str
    points_earned: int

MOCK_MCQS = {
    "Operating Systems": [
        {
            "id": 1,
            "question": "Which of the following is not a necessary condition for deadlock?",
            "options": ["Mutual Exclusion", "Hold and Wait", "Preemption", "Circular Wait"],
            "correct_option": 2,
            "explanation": "Preemption is NOT a condition. No preemption is the actual condition. If resources can be preempted, deadlock can be broken."
        },
        {
            "id": 2,
            "question": "What is translation lookaside buffer (TLB) used for?",
            "options": ["Page translation cache", "Hard disk cache", "Process scheduling", "Interrupt handling"],
            "correct_option": 0,
            "explanation": "A TLB is a memory cache that stores recent translations of virtual memory to physical addresses for faster retrieval."
        }
    ],
    "DBMS": [
        {
            "id": 1,
            "question": "Which normal form deals with multi-valued dependencies?",
            "options": ["1NF", "2NF", "3NF", "4NF"],
            "correct_option": 3,
            "explanation": "Fourth Normal Form (4NF) specifically addresses multi-valued dependencies where one key maps to multiple independent attributes."
        },
        {
            "id": 2,
            "question": "What does ACID stand for in DBMS?",
            "options": [
                "Atomicity, Consistency, Isolation, Durability",
                "Aggregation, Concurrency, Integrity, Distribution",
                "Authentication, Connection, Indexing, Delivery",
                "Access, Command, Instruction, Description"
            ],
            "correct_option": 0,
            "explanation": "ACID properties guarantee that database transactions are processed reliably (Atomicity, Consistency, Isolation, Durability)."
        }
    ],
    "Computer Networks": [
        {
            "id": 1,
            "question": "Which layer of the OSI model does IP (Internet Protocol) run on?",
            "options": ["Data Link Layer", "Network Layer", "Transport Layer", "Application Layer"],
            "correct_option": 1,
            "explanation": "IP is a routing protocol operating at Layer 3 (Network Layer) of the OSI stack."
        }
    ],
    "Data Structures": [
        {
            "id": 1,
            "question": "What is the worst-case time complexity of lookup in a Binary Search Tree (BST)?",
            "options": ["O(1)", "O(log N)", "O(N)", "O(N log N)"],
            "correct_option": 2,
            "explanation": "In a skewed BST (degenerated into a linked list), lookup takes O(N) time."
        }
    ]
}

@router.get("/quiz")
def get_daily_quiz(
    topic: Optional[str] = None,
    db: Session = Depends(get_db),
    firebase_user: dict = Depends(verify_firebase_token)
):
    uid = firebase_user["uid"]
    
    # If no topic requested, find the user's weakest topic from placement progress
    if not topic:
        progress = db.query(PlacementProgress).filter(PlacementProgress.user_id == uid).first()
        if progress and progress.topic_performance:
            perf = json.loads(progress.topic_performance)
            # Find topic with lowest success rate (correct / total) where total > 0
            weakest_topic = "Data Structures"
            min_rate = 1.0
            for t, stats in perf.items():
                if stats["total"] > 0:
                    rate = stats["correct"] / stats["total"]
                    if rate < min_rate:
                        min_rate = rate
                        weakest_topic = t
            topic = weakest_topic
        else:
            topic = random.choice(list(MOCK_MCQS.keys()))
            
    # Try to generate MCQs dynamically using Gemini API
    prompt = f"""
    Generate 5 high-quality multiple choice questions (MCQs) for a B.Tech Computer Science placement exam on the topic: '{topic}'.
    Format the response as a JSON array of objects. Each object must have:
    - "id": integer index
    - "question": "question string"
    - "options": ["Option A", "Option B", "Option C", "Option D"]
    - "correct_option": integer (0 for A, 1 for B, 2 for C, 3 for D)
    - "explanation": "detailed explanation of why the answer is correct"
    """
    
    try:
        model = GeminiService.get_model()
        if model:
            response = model.generate_content(
                prompt,
                generation_config={"response_mime_type": "application/json"}
            )
            questions = json.loads(response.text)
            return {"topic": topic, "questions": questions, "source": "AI"}
    except Exception:
        pass
        
    # Offline Fallback
    local_questions = MOCK_MCQS.get(topic, MOCK_MCQS["Data Structures"])
    return {"topic": topic, "questions": local_questions, "source": "local_bank"}

@router.post("/submit")
def submit_quiz_results(
    data: SubmitScoreSchema,
    db: Session = Depends(get_db),
    firebase_user: dict = Depends(verify_firebase_token)
):
    uid = firebase_user["uid"]
    
    # Retrieve or create progress record
    progress = db.query(PlacementProgress).filter(PlacementProgress.user_id == uid).first()
    if not progress:
        progress = PlacementProgress(
            user_id=uid,
            mcq_correct=0,
            mcq_total=0,
            coding_solved=0,
            topic_performance=json.dumps({})
        )
        db.add(progress)
        db.commit()
        db.refresh(progress)
        
    progress.mcq_correct += data.mcq_correct
    progress.mcq_total += data.mcq_total
    
    # Update individual topic performance
    perf = {}
    if progress.topic_performance:
        perf = json.loads(progress.topic_performance)
        
    if data.topic not in perf:
        perf[data.topic] = {"total": 0, "correct": 0}
        
    perf[data.topic]["total"] += data.mcq_total
    perf[data.topic]["correct"] += data.mcq_correct
    
    progress.topic_performance = json.dumps(perf)
    
    # Award points to the user profile
    user = db.query(User).filter(User.firebase_uid == uid).first()
    if user:
        user.points += data.points_earned
        user.study_hours += 0.25
        db.commit()
        
    return {
        "status": "success",
        "total_mcq_correct": progress.mcq_correct,
        "total_mcq_count": progress.mcq_total,
        "topic_performance": perf
    }
