"""Optional FastAPI layer:  uvicorn api:app --reload   (POST /ask)"""
import os
from fastapi import FastAPI
from pydantic import BaseModel
from attendance_agent import Coordinator, init_db, DB

if not os.path.exists(DB): init_db()
app, co = FastAPI(title="Biometric Attendance Agent"), Coordinator()

class Ask(BaseModel):
    role: str       # student | staff | admin  (replace with real auth/JWT)
    user_id: str
    text: str

@app.post("/ask")
def ask(a: Ask): return {"answer": co.handle(a.role, a.user_id, a.text)}
