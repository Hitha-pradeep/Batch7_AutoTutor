from fastapi import APIRouter, Depends, HTTPException
from auth import get_current_user
from database import get_db, now, update_topic_stats
from schemas import CoreGenerateRequest, CoreAnswerRequest, CoreDoubtRequest
from routers.quiz import _split_glued_options, _normalize_answer, _validate_quiz_payload
import random
import time
import llm

router = APIRouter(prefix="/api/core", tags=["core-subjects"])

VALID_SUBJECTS = {"DBMS", "OS", "CN"}
VALID_DIFF = {"Easy", "Medium", "Hard"}
VALID_TYPES = {"MCQ", "Fill in the Blanks", "True/False", "Short Answer"}

SUBJECT_TOPICS = {
    "DBMS": [
        "ER model and keys", "normalization", "SQL queries and joins",
        "transactions and ACID properties", "concurrency control", "indexing",
        "CAP theorem and NoSQL", "database recovery",
    ],
    "OS": [
        "process management", "CPU scheduling algorithms", "memory management",
        "paging and segmentation", "deadlocks", "threads and concurrency",
        "file systems", "synchronization (semaphores/mutex)",
    ],
    "CN": [
        "OSI and TCP/IP models", "IP addressing and subnetting", "routing protocols",
        "TCP vs UDP", "DNS", "HTTP/HTTPS", "network security basics", "congestion control",
    ],
}


@router.get("/options")
def options():
    return {
        "subjects": sorted(VALID_SUBJECTS),
        "difficulties": ["Easy", "Medium", "Hard"],
        "question_types": sorted(VALID_TYPES),
        "topics": SUBJECT_TOPICS,
    }


@router.post("/generate")
async def generate_core_question(req: CoreGenerateRequest, user=Depends(get_current_user)):
    if req.subject not in VALID_SUBJECTS:
        raise HTTPException(400, "Invalid subject. Must be one of DBMS, OS, CN.")

    with get_db() as db:
        weak = db.execute(
            """SELECT topic, attempts, correct FROM topic_stats
               WHERE user_id=? AND attempts>=2 ORDER BY (CAST(correct AS FLOAT)/attempts) ASC LIMIT 3""",
            (user["id"],),
        ).fetchall()
        recent = db.execute(
            """SELECT question, topic FROM core_attempts
               WHERE user_id=? AND subject=? AND question_type=? ORDER BY id DESC LIMIT 6""",
            (user["id"], req.subject, req.question_type),
        ).fetchall()
    weak_topics = [r["topic"] for r in weak if r["topic"] and r["topic"].lower() != "general"] if weak else []
    recent_questions = [r["question"] for r in recent]
    recent_topics = {r["topic"] for r in recent}

    pool = SUBJECT_TOPICS.get(req.subject, [])
    fresh_pool = [t for t in pool if t not in recent_topics] or pool
    if weak_topics and random.random() < 0.4:
        target_topic = random.choice(weak_topics)
    else:
        target_topic = random.choice(fresh_pool)

    system = (
        f"You are an expert {req.subject} instructor preparing a student for campus placement interviews. "
        "Always respond with STRICT JSON only, no prose, no markdown fences. "
        "Every question you generate must be original and different from any question you've asked before."
    )
    if req.question_type == "MCQ":
        type_instructions = (
            'Return "options" as a JSON array of exactly 4 SEPARATE strings, one per array element '
            '(e.g. ["A) FCFS", "B) SJF", "C) Round Robin", "D) Priority"]) — never combine them into one string.'
        )
    else:
        type_instructions = (
            'Return "options" as an empty array []. Put the expected answer text in "correct_answer".'
        )

    avoid_block = ""
    if recent_questions:
        joined = "\n".join(f"- {q[:150]}" for q in recent_questions)
        avoid_block = f"\nDo NOT repeat or closely resemble any of these recently asked questions:\n{joined}\n"

    prompt = f"""Generate ONE {req.question_type} question for the subject {req.subject},
at {req.difficulty} difficulty, aimed at a placement/interview aspirant.
The question MUST specifically be about this topic: {target_topic}.
{avoid_block}
Return strict JSON with this exact schema:
{{
  "question": "the question text",
  "options": [],
  "correct_answer": "the correct option text or exact expected answer",
  "explanation": "a short explanation of why this is correct",
  "topic": "a short topic tag e.g. deadlocks, normalization, routing"
}}
{type_instructions}
"""
    data = None
    seed = int(time.time() * 1000) % 1_000_000
    for _ in range(3):
        candidate = await llm.generate_json(prompt, system=system, temperature=0.85, seed=seed)
        if _validate_quiz_payload(candidate, req.question_type):
            if candidate.get("question") not in recent_questions:
                data = candidate
                break
        seed += 977
    if data is None:
        raise HTTPException(502, "The local model couldn't produce a well-formed question. Please try again.")

    with get_db() as db:
        cur = db.execute(
            """INSERT INTO core_attempts
               (user_id, subject, difficulty, question_type, question, options, correct_answer, explanation, topic, created_at)
               VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (
                user["id"],
                req.subject,
                req.difficulty,
                req.question_type,
                data.get("question", ""),
                str(data.get("options", [])),
                str(data.get("correct_answer", "")),
                data.get("explanation", ""),
                data.get("topic", "general"),
                now(),
            ),
        )
        attempt_id = cur.lastrowid

    return {
        "attempt_id": attempt_id,
        "question": data.get("question", ""),
        "options": data.get("options", []),
        "question_type": req.question_type,
        "subject": req.subject,
        "topic": data.get("topic", "general"),
    }


@router.post("/answer")
async def answer_core_question(req: CoreAnswerRequest, user=Depends(get_current_user)):
    with get_db() as db:
        attempt = db.execute(
            "SELECT * FROM core_attempts WHERE id=? AND user_id=?",
            (req.attempt_id, user["id"]),
        ).fetchone()
        if not attempt:
            raise HTTPException(404, "Attempt not found")

    if attempt["question_type"] in ("MCQ", "True/False"):
        is_correct = _normalize_answer(req.user_answer) == _normalize_answer(attempt["correct_answer"])
        feedback = (
            "That's right." if is_correct else f"Not quite — the correct answer is {attempt['correct_answer']}."
        )
    else:
        system = (
            "You are a strict but fair grader. The correct answer is already known and provided to you — "
            "your only job is to judge whether the student's answer matches it (allowing equivalent phrasing). "
            "Never state a different answer than the one provided as correct. Respond with STRICT JSON only."
        )
        prompt = f"""Question: {attempt['question']}
The verified correct answer is: {attempt['correct_answer']}
Student's answer: {req.user_answer}

Return strict JSON:
{{"is_correct": true/false, "feedback": "1-3 sentence explanation tailored to the student's answer, consistent with the verified correct answer above"}}
"""
        result = await llm.generate_json(prompt, system=system)
        is_correct = bool(result.get("is_correct", False))
        feedback = result.get("feedback", "")

    with get_db() as db:
        db.execute(
            "UPDATE core_attempts SET user_answer=?, is_correct=? WHERE id=?",
            (req.user_answer, 1 if is_correct else 0, req.attempt_id),
        )
    update_topic_stats(user["id"], attempt["topic"], is_correct)

    return {
        "is_correct": is_correct,
        "feedback": feedback,
        "correct_answer": attempt["correct_answer"],
        "explanation": attempt["explanation"],
    }


@router.get("/history")
def history(user=Depends(get_current_user)):
    with get_db() as db:
        rows = db.execute(
            "SELECT * FROM core_attempts WHERE user_id=? ORDER BY id DESC LIMIT 50",
            (user["id"],),
        ).fetchall()
    return [dict(r) for r in rows]


# --- Doubt / chat box: answers any DBMS/OS/CN question directly, separate from the quiz flow ---

@router.post("/ask")
async def ask_doubt(req: CoreDoubtRequest, user=Depends(get_current_user)):
    if req.subject not in VALID_SUBJECTS:
        raise HTTPException(400, "Invalid subject. Must be one of DBMS, OS, CN.")
    question = req.question.strip()
    if not question:
        raise HTTPException(400, "Question cannot be empty")

    system = (
        f"You are an expert {req.subject} tutor helping a student prepare for placement interviews. "
        "Answer ONLY the exact question the student asked — do not add unrelated background, "
        "do not turn it into a broader lecture. Be direct and concise, and include a short example "
        "only if it genuinely helps clarify the answer."
    )
    prompt = f"Student's {req.subject} question:\n{question}\n\nAnswer clearly and directly."
    answer = await llm.generate_text(prompt, system=system, temperature=0.3)

    with get_db() as db:
        db.execute(
            "INSERT INTO doubt_queries (user_id, subject, question, answer, created_at) VALUES (?,?,?,?,?)",
            (user["id"], req.subject, question, answer, now()),
        )

    return {"subject": req.subject, "question": question, "answer": answer}


@router.get("/doubts")
def doubt_history(user=Depends(get_current_user)):
    with get_db() as db:
        rows = db.execute(
            "SELECT * FROM doubt_queries WHERE user_id=? ORDER BY id DESC LIMIT 50",
            (user["id"],),
        ).fetchall()
    return [dict(r) for r in rows]
