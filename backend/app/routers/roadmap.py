from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import List, Optional
import json

from app.core.database import get_db
from app.core.security import verify_firebase_token
from app.models.models import Roadmap, User
from app.services.gemini import GeminiService

router = APIRouter(prefix="/roadmap", tags=["Career Roadmap"])

class GenerateRoadmapSchema(BaseModel):
    career_goal: str
    current_skills: List[str]

class UpdateNodeSchema(BaseModel):
    status: str  # todo, in-progress, done

@router.post("/generate")
def create_roadmap(
    data: GenerateRoadmapSchema,
    db: Session = Depends(get_db),
    firebase_user: dict = Depends(verify_firebase_token)
):
    uid = firebase_user["uid"]
    
    if not data.career_goal.strip():
        raise HTTPException(status_code=400, detail="Career goal cannot be empty.")
        
    # Generate using Gemini
    report = GeminiService.generate_roadmap(data.career_goal, data.current_skills)
    
    roadmap = Roadmap(
        user_id=uid,
        title=report.get("title", f"Roadmap for {data.career_goal}"),
        nodes=json.dumps(report.get("nodes", []))
    )
    
    db.add(roadmap)
    
    # Award points
    user = db.query(User).filter(User.firebase_uid == uid).first()
    if user:
        user.points += 150
        db.commit()
        
    db.commit()
    db.refresh(roadmap)
    
    return {
        "id": roadmap.id,
        "title": roadmap.title,
        "nodes": report.get("nodes", []),
        "created_at": roadmap.created_at
    }

@router.get("")
def list_roadmaps(
    db: Session = Depends(get_db),
    firebase_user: dict = Depends(verify_firebase_token)
):
    uid = firebase_user["uid"]
    roadmaps = db.query(Roadmap).filter(Roadmap.user_id == uid).order_by(Roadmap.created_at.desc()).all()
    
    return [
        {
            "id": r.id,
            "title": r.title,
            "nodes": json.loads(r.nodes) if r.nodes else [],
            "created_at": r.created_at
        }
        for r in roadmaps
    ]

@router.put("/{roadmap_id}/node/{node_id}")
def update_roadmap_node(
    roadmap_id: int,
    node_id: str,
    data: UpdateNodeSchema,
    db: Session = Depends(get_db),
    firebase_user: dict = Depends(verify_firebase_token)
):
    uid = firebase_user["uid"]
    roadmap = db.query(Roadmap).filter(Roadmap.id == roadmap_id, Roadmap.user_id == uid).first()
    if not roadmap:
        raise HTTPException(status_code=404, detail="Roadmap not found")
        
    nodes = json.loads(roadmap.nodes)
    
    node_found = False
    for node in nodes:
        if node["id"] == node_id:
            node["status"] = data.status
            node_found = True
            break
            
    if not node_found:
        raise HTTPException(status_code=404, detail="Roadmap node not found")
        
    roadmap.nodes = json.dumps(nodes)
    
    # Award minor study points if a node is completed
    if data.status == "done":
        user = db.query(User).filter(User.firebase_uid == uid).first()
        if user:
            user.points += 100
            user.study_hours += 0.5
            
    db.commit()
    
    return {
        "status": "success",
        "nodes": nodes
    }
