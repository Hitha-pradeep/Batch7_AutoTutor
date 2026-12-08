from fastapi import APIRouter, Depends, HTTPException
from auth import get_current_user
from database import get_db, now, update_topic_stats
from schemas import QuizGenerateRequest, QuizAnswerRequest, QuizAgenticGenerateRequest
import random
import re
import time
import llm
from agents.pipeline import run_quiz_generate_pipeline, run_quiz_evaluate_pipeline

router = APIRouter(prefix="/api/quiz", tags=["quiz"])

VALID_LANGS = {"C", "Python", "Java", "C++"}
VALID_DIFF = {"Easy", "Medium", "Hard"}
VALID_TYPES = {"MCQ", "Fill in the Blanks", "Code Completion", "True/False", "Short Answer"}

COMMON_TOPICS = [
    "variables and data types", "operators and expressions", "conditionals (if/else)",
    "loops", "functions/methods", "arrays", "strings", "recursion", "error handling",
]
LANG_TOPICS = {
    "C": COMMON_TOPICS + ["pointers", "structs", "memory allocation (malloc/free)", "file I/O", "preprocessor macros"],
    "C++": COMMON_TOPICS + ["classes and objects", "inheritance", "STL containers", "references", "templates", "operator overloading"],
    "Java": COMMON_TOPICS + ["classes and objects", "interfaces", "collections (List/Map/Set)", "exceptions (try/catch)", "generics"],
    "Python": COMMON_TOPICS + ["list comprehensions", "dictionaries", "generators/iterators", "decorators", "tuples and sets"],
}

OPTION_LETTER_RE = re.compile(r"^\s*[A-Da-d][\)\.\:]\s*")


def _split_glued_options(raw_options):
    """Small local models sometimes glue all 4 options into a single string
    like 'A) whileB) do-whileC) forD) switch'. Detect and split that case."""
    if len(raw_options) == 1 and isinstance(raw_options[0], str):
        glued = raw_options[0]
        # split right before each option letter marker (B), C), D) ...)
        parts = re.split(r"(?=[A-D]\))", glued)
        parts = [p.strip() for p in parts if p.strip()]
        if len(parts) >= 2:
            return parts
    return raw_options


def _normalize_answer(text: str) -> str:
    text = OPTION_LETTER_RE.sub("", str(text)).strip().lower()
    text = re.sub(r"\s+", " ", text)
    return text


def _validate_quiz_payload(data: dict, question_type: str) -> bool:
    if not data.get("question") or not data.get("correct_answer"):
        return False
    if question_type == "MCQ":
        opts = data.get("options") or []
        opts = _split_glued_options(opts)
        data["options"] = opts
        if len(opts) < 4:
            return False
        norm_opts = {_normalize_answer(o) for o in opts}
        if len(norm_opts) < 4:  # duplicates
            return False
    else:
        # Non-MCQ questions must never show options in the UI.
        data["options"] = []
        if question_type == "Code Completion" and "```" not in data["question"] and "____" not in data["question"]:
            return False
    return True


@router.get("/options")
def options():
    return {
        "languages": sorted(VALID_LANGS),
        "difficulties": ["Easy", "Medium", "Hard"],
        "question_types": sorted(VALID_TYPES),
    }


@router.post("/generate")
async def generate_quiz(req: QuizGenerateRequest, user=Depends(get_current_user)):
    # Agentic touch: look at the user's recent weak topics for this language
    # and bias the question toward one of them if they exist.
    with get_db() as db:
        weak = db.execute(
            """SELECT topic, attempts, correct FROM topic_stats
               WHERE user_id=? AND attempts>=2 ORDER BY (CAST(correct AS FLOAT)/attempts) ASC LIMIT 3""",
            (user["id"],),
        ).fetchall()
        recent = db.execute(
            """SELECT question, topic FROM quiz_attempts
               WHERE user_id=? AND language=? AND question_type=? ORDER BY id DESC LIMIT 6""",
            (user["id"], req.language, req.question_type),
        ).fetchall()
    weak_topics = [r["topic"] for r in weak if r["topic"] and r["topic"].lower() != "general"] if weak else []
    recent_questions = [r["question"] for r in recent]
    recent_topics = {r["topic"] for r in recent}

    # Pick a concrete target topic ourselves rather than leaving it entirely to the
    # small model, which otherwise defaults to the same "easy" topic every time.
    pool = LANG_TOPICS.get(req.language, COMMON_TOPICS)
    fresh_pool = [t for t in pool if t not in recent_topics] or pool
    if weak_topics and random.random() < 0.4:
        target_topic = random.choice(weak_topics)
    else:
        target_topic = random.choice(fresh_pool)

    system = (
        "You are an expert programming tutor creating quiz questions. "
        "Always respond with STRICT JSON only, no prose, no markdown fences. "
        "Every question you generate must be original and different from any question you've asked before."
    )
    if req.question_type == "MCQ":
        type_instructions = (
            'Return "options" as a JSON array of exactly 4 SEPARATE strings, one per array element '
            '(e.g. ["A) while", "B) do-while", "C) for", "D) switch"]) — never combine them into one string.'
        )
    elif req.question_type == "Code Completion":
        type_instructions = (
            'Return "options" as an empty array []. The "question" field MUST contain an actual short code '
            "snippet wrapped in triple backticks with a blank marked as ____ that the learner needs to fill in. "
            'Put the exact text that fills the blank in "correct_answer".'
        )
    else:
        type_instructions = (
            'Return "options" as an empty array []. Put the expected answer text in "correct_answer".'
        )

    avoid_block = ""
    if recent_questions:
        joined = "\n".join(f"- {q[:150]}" for q in recent_questions)
        avoid_block = f"\nDo NOT repeat or closely resemble any of these recently asked questions:\n{joined}\n"

    prompt = f"""Generate ONE {req.question_type} quiz question for the {req.language} programming language,
at {req.difficulty} difficulty.
The question MUST specifically be about this topic: {target_topic}.
{avoid_block}
Return strict JSON with this exact schema:
{{
  "question": "the question text",
  "options": [],
  "correct_answer": "the correct option text or exact expected answer",
  "explanation": "a short explanation of why this is correct",
  "topic": "a short topic tag e.g. loops, pointers, recursion, OOP, exceptions"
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
        seed += 977  # jump to a different sampling path on retry
    if data is None:
        raise HTTPException(502, "The local model couldn't produce a well-formed question. Please try again.")

    with get_db() as db:
        cur = db.execute(
            """INSERT INTO quiz_attempts
               (user_id, language, difficulty, question_type, question, correct_answer, explanation, topic, created_at)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (
                user["id"],
                req.language,
                req.difficulty,
                req.question_type,
                data.get("question", ""),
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
        "topic": data.get("topic", "general"),
    }


@router.post("/answer")
async def answer_quiz(req: QuizAnswerRequest, user=Depends(get_current_user)):
    with get_db() as db:
        attempt = db.execute(
            "SELECT * FROM quiz_attempts WHERE id=? AND user_id=?",
            (req.attempt_id, user["id"]),
        ).fetchone()
        if not attempt:
            raise HTTPException(404, "Attempt not found")

    # For MCQ / True-False we already know the ground truth exactly, so grade
    # deterministically instead of asking a small local model to re-derive it
    # (which can hallucinate a different "correct" answer in its feedback).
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
            "UPDATE quiz_attempts SET user_answer=?, is_correct=? WHERE id=?",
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
            "SELECT * FROM quiz_attempts WHERE user_id=? ORDER BY id DESC LIMIT 50",
            (user["id"],),
        ).fetchall()
    return [dict(r) for r in rows]


# --- Multi-Agent + RAG powered features (additive - /generate and /answer above are unchanged) ---

@router.post("/agentic-generate")
async def agentic_generate_quiz(req: QuizAgenticGenerateRequest, user=Depends(get_current_user)):
    """Difficulty Adapter -> Question Generator agents, grounded against the
    concept knowledge base via RAG. Same weak-topic-aware personalization as
    /generate, but run through the explicit multi-agent pipeline."""
    with get_db() as db:
        weak = db.execute(
            """SELECT topic, attempts, correct FROM topic_stats
               WHERE user_id=? AND attempts>=2 ORDER BY (CAST(correct AS FLOAT)/attempts) ASC LIMIT 3""",
            (user["id"],),
        ).fetchall()
        recent = db.execute(
            """SELECT question, topic FROM quiz_attempts
               WHERE user_id=? AND language=? AND question_type=? ORDER BY id DESC LIMIT 6""",
            (user["id"], req.language, req.question_type),
        ).fetchall()
        recent_scores = db.execute(
            "SELECT is_correct FROM quiz_attempts WHERE user_id=? AND is_correct IS NOT NULL ORDER BY id DESC LIMIT 10",
            (user["id"],),
        ).fetchall()

    weak_topics = [r["topic"] for r in weak if r["topic"] and r["topic"].lower() != "general"] if weak else []
    recent_questions = [r["question"] for r in recent]
    recent_topics = {r["topic"] for r in recent}
    avg_recent_score = (
        sum(r["is_correct"] for r in recent_scores) / len(recent_scores) if recent_scores else None
    )

    pool = LANG_TOPICS.get(req.language, COMMON_TOPICS)
    fresh_pool = [t for t in pool if t not in recent_topics] or pool
    target_topic = random.choice(weak_topics) if (weak_topics and random.random() < 0.4) else random.choice(fresh_pool)

    payload = {
        "language": req.language,
        "difficulty": req.difficulty,
        "question_type": req.question_type,
        "target_topic": target_topic,
        "recent_questions": recent_questions,
        "user_stats": {"avg_recent_score": avg_recent_score, "weak_topics": weak_topics},
    }
    data = await run_quiz_generate_pipeline(payload)

    if data.get("generation_failed") or not data.get("question"):
        raise HTTPException(502, "The local model couldn't produce a well-formed question. Please try again.")

    with get_db() as db:
        cur = db.execute(
            """INSERT INTO quiz_attempts
               (user_id, language, difficulty, question_type, question, correct_answer, explanation, topic, created_at)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (
                user["id"], req.language, req.difficulty, req.question_type,
                data.get("question", ""), str(data.get("correct_answer", "")),
                data.get("explanation", ""), data.get("topic", "general"), now(),
            ),
        )
        attempt_id = cur.lastrowid

    return {
        "attempt_id": attempt_id,
        "question": data.get("question", ""),
        "options": data.get("options", []),
        "question_type": req.question_type,
        "topic": data.get("topic", "general"),
        "_meta": data.get("_meta", {}),
    }


@router.post("/agentic-answer")
async def agentic_answer_quiz(req: QuizAnswerRequest, user=Depends(get_current_user)):
    """Evaluator Agent + RAG: grades the learner's answer the same way as
    /answer, routed through the explicit agent pipeline for consistency with
    the other agentic endpoints."""
    with get_db() as db:
        attempt = db.execute(
            "SELECT * FROM quiz_attempts WHERE id=? AND user_id=?",
            (req.attempt_id, user["id"]),
        ).fetchone()
        if not attempt:
            raise HTTPException(404, "Attempt not found")

    payload = {
        "question_type": attempt["question_type"],
        "question": attempt["question"],
        "correct_answer": attempt["correct_answer"],
        "user_answer": req.user_answer,
    }
    result = await run_quiz_evaluate_pipeline(payload)
    is_correct = bool(result.get("is_correct", False))

    with get_db() as db:
        db.execute(
            "UPDATE quiz_attempts SET user_answer=?, is_correct=? WHERE id=?",
            (req.user_answer, 1 if is_correct else 0, req.attempt_id),
        )
    update_topic_stats(user["id"], attempt["topic"], is_correct)

    return {
        "is_correct": is_correct,
        "feedback": result.get("feedback", ""),
        "correct_answer": attempt["correct_answer"],
        "explanation": attempt["explanation"],
        "_meta": result.get("_meta", {}),
    }
