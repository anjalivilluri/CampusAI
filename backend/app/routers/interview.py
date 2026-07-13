from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional, List
import json
import uuid

from app.core.database import get_db
from app.core.security import verify_firebase_token
from app.models.models import InterviewSession, User
from app.services.gemini import GeminiService

router = APIRouter(prefix="/interview", tags=["Mock Interview"])

class StartSessionSchema(BaseModel):
    domain: str

class SubmitAnswerSchema(BaseModel):
    session_id: str
    answer: str

# Standard initial questions for each domain to boot the interview quickly
DOMAIN_BOOTSTRAP_QUESTIONS = {
    "Python": "Can you explain the difference between a list and a tuple in Python, and when you would use one over the other?",
    "Java": "What is the difference between JVM, JRE, and JDK in Java? Explain how memory is managed.",
    "C++": "What are virtual functions in C++? Why do we need them, and how does dynamic dispatch work under the hood?",
    "DBMS": "What is Database Normalization? Explain the difference between 2NF and 3NF with a brief example.",
    "OS": "What is a deadlock in Operating Systems? What are the four necessary conditions for a deadlock to occur?",
    "Computer Networks": "Can you explain the 3-Way Handshake process in TCP and how it establishes a connection?",
    "OOPS": "What is Polymorphism in Object-Oriented Programming? Give an example of compile-time and run-time polymorphism.",
    "HR": "Tell me about yourself. What are your key technical strengths, and why should we hire you for this software engineering role?"
}

@router.post("/sessions")
def start_interview(
    data: StartSessionSchema,
    db: Session = Depends(get_db),
    firebase_user: dict = Depends(verify_firebase_token)
):
    uid = firebase_user["uid"]
    
    # Generate the initial question
    domain = data.domain
    initial_question = DOMAIN_BOOTSTRAP_QUESTIONS.get(
        domain, 
        f"Welcome to the {domain} interview. Tell me about your experience working with {domain} technologies."
    )
    
    # Save session
    session = InterviewSession(
        id=str(uuid.uuid4()),
        user_id=uid,
        domain=domain,
        score=0,
        evaluation_metrics=json.dumps({"technical": 0, "communication": 0, "grammar": 0}),
        feedback="Interview in progress...",
        questions_answers=json.dumps([{"q": initial_question, "a": "", "eval": None}])
    )
    
    db.add(session)
    db.commit()
    db.refresh(session)
    
    return {
        "session_id": session.id,
        "domain": session.domain,
        "current_question": initial_question,
        "question_number": 1,
        "total_questions": 5
    }

@router.post("/submit-answer")
def submit_answer(
    data: SubmitAnswerSchema,
    db: Session = Depends(get_db),
    firebase_user: dict = Depends(verify_firebase_token)
):
    uid = firebase_user["uid"]
    session = db.query(InterviewSession).filter(InterviewSession.id == data.session_id, InterviewSession.user_id == uid).first()
    if not session:
        raise HTTPException(status_code=404, detail="Interview session not found")
        
    qa_list = json.loads(session.questions_answers)
    
    # Find the current question (the one without an answer yet)
    current_index = -1
    for i, qa in enumerate(qa_list):
        if qa["a"] == "":
            current_index = i
            break
            
    if current_index == -1:
        raise HTTPException(status_code=400, detail="All questions in this session have already been answered.")
        
    # Evaluate the answer
    current_q = qa_list[current_index]["q"]
    user_ans = data.answer
    
    eval_result = GeminiService.evaluate_interview_answer(session.domain, current_q, user_ans)
    
    # Update current question-answer node
    qa_list[current_index]["a"] = user_ans
    qa_list[current_index]["eval"] = eval_result
    
    # Determine next steps
    is_finished = False
    next_question = None
    question_number = current_index + 1
    
    if question_number < 5:
        # Generate next question dynamically using Gemini
        context = "\n".join([f"Q: {item['q']}\nA: {item['a']}" for item in qa_list[:question_number]])
        prompt = f"""
        You are conducting a B.Tech CSE mock interview in the domain '{session.domain}'.
        So far, the dialogue has been:
        {context}
        
        Generate the next single logical interview question. Do not include any greeting or conversational fluff. Ask the question directly.
        """
        next_question = GeminiService.generate_chat_response(prompt, personality="mock_interviewer")
        qa_list.append({"q": next_question, "a": "", "eval": None})
    else:
        is_finished = True
        
    # Save the updated dialogue list back to the DB
    session.questions_answers = json.dumps(qa_list)
    
    if is_finished:
        # Compile aggregate metrics
        scores = [item["eval"]["score"] for item in qa_list if item["eval"]]
        tech_scores = [item["eval"]["technical_knowledge"] for item in qa_list if item["eval"]]
        comm_scores = [item["eval"]["communication"] for item in qa_list if item["eval"]]
        gram_scores = [item["eval"]["grammar_vocabulary"] for item in qa_list if item["eval"]]
        
        avg_score = int(sum(scores) / len(scores)) if scores else 0
        avg_tech = int(sum(tech_scores) / len(tech_scores)) if tech_scores else 0
        avg_comm = int(sum(comm_scores) / len(comm_scores)) if comm_scores else 0
        avg_gram = int(sum(gram_scores) / len(gram_scores)) if gram_scores else 0
        
        session.score = avg_score
        session.evaluation_metrics = json.dumps({
            "technical": avg_tech,
            "communication": avg_comm,
            "grammar": avg_gram
        })
        
        # Request a final wrap-up recommendation
        conclusion_prompt = f"""
        Provide a final overview evaluation summary for this candidate.
        Domain: {session.domain}
        Overall Score: {avg_score}/100
        Technical Competence: {avg_tech}/100
        Communication Level: {avg_comm}/100
        Grammar & Vocabulary: {avg_gram}/100
        
        Give a structured career recommendation (under 200 words) advising the student on what specific areas of the domain they must revise to prepare for real placements.
        """
        session.feedback = GeminiService.generate_chat_response(conclusion_prompt, personality="mock_interviewer")
        
        # Add points and hours for completing the interview
        user = db.query(User).filter(User.firebase_uid == uid).first()
        if user:
            user.study_hours += 1.0  # Full mock interview counts as 1 study hour
            user.points += 500      # Big placement prep reward
            
    db.commit()
    
    return {
        "evaluation": eval_result,
        "is_finished": is_finished,
        "next_question": next_question,
        "question_number": question_number + 1 if not is_finished else 5,
        "total_questions": 5,
        "final_report": {
            "score": session.score,
            "metrics": json.loads(session.evaluation_metrics) if is_finished else None,
            "feedback": session.feedback if is_finished else None
        } if is_finished else None
    }

@router.get("/history")
def get_interview_history(
    db: Session = Depends(get_db),
    firebase_user: dict = Depends(verify_firebase_token)
):
    uid = firebase_user["uid"]
    history = db.query(InterviewSession).filter(InterviewSession.user_id == uid).order_by(InterviewSession.created_at.desc()).all()
    
    return [
        {
            "id": h.id,
            "domain": h.domain,
            "score": h.score,
            "evaluation_metrics": json.loads(h.evaluation_metrics) if h.evaluation_metrics else {},
            "feedback": h.feedback,
            "created_at": h.created_at
        }
        for h in history
    ]
