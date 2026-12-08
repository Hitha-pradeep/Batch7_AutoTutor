from pydantic import BaseModel
from typing import Optional, List, Any


class RegisterRequest(BaseModel):
    username: str
    password: str


class LoginRequest(BaseModel):
    username: str
    password: str


class QuizGenerateRequest(BaseModel):
    language: str
    difficulty: str
    question_type: str


class QuizAnswerRequest(BaseModel):
    attempt_id: int
    user_answer: str


class CodeExplainRequest(BaseModel):
    language: str
    code: str


class CodeQuestionsRequest(BaseModel):
    language: str
    code: str
    count: Optional[int] = 3


class PracticeGenerateRequest(BaseModel):
    language: str
    difficulty: str


class PracticeSubmitRequest(BaseModel):
    attempt_id: int
    submitted_code: str


class PracticeDraftRequest(BaseModel):
    attempt_id: int
    code: str


class DebugRequest(BaseModel):
    language: str
    buggy_code: str


# --- Multi-Agent + RAG additions (Practice / Debugging / Code Understanding / Quiz) ---
# These are additive - existing request/response shapes above are untouched.

class PracticeAgenticExplainRequest(BaseModel):
    attempt_id: int


class PracticeHintRequest(BaseModel):
    attempt_id: int
    current_code: Optional[str] = ""
    level: Optional[int] = 1  # 1 = gentle nudge, 2 = approach outline, 3 = near-solution


class PracticeAgenticSolutionRequest(BaseModel):
    attempt_id: int


class DebugAgenticRequest(BaseModel):
    language: str
    buggy_code: str


class CodeAgenticExplainRequest(BaseModel):
    language: str
    code: str


class QuizAgenticGenerateRequest(BaseModel):
    language: str
    difficulty: str
    question_type: str


# --- DBMS / OS / CN core-subjects feature ---

class CoreGenerateRequest(BaseModel):
    subject: str  # "DBMS" | "OS" | "CN"
    difficulty: str
    question_type: str


class CoreAnswerRequest(BaseModel):
    attempt_id: int
    user_answer: str


class CoreDoubtRequest(BaseModel):
    subject: str  # "DBMS" | "OS" | "CN"
    question: str
