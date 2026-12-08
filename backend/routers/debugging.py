from fastapi import APIRouter, Depends
from auth import get_current_user
from database import get_db, now, update_topic_stats
from schemas import DebugRequest, DebugAgenticRequest
import llm
from agents.pipeline import run_debug_pipeline

router = APIRouter(prefix="/api/debug", tags=["debugging"])


@router.post("/analyze")
async def analyze_bug(req: DebugRequest, user=Depends(get_current_user)):
    system = "You are an expert debugger. Respond with STRICT JSON only."
    prompt = f"""The following {req.language} code has one or more bugs.

CODE:
```
{req.buggy_code}
```

Return strict JSON:
{{
  "errors_found": [
    {{"line_number": 0, "issue": "description of the bug", "why": "why it's a problem"}}
  ],
  "fixed_code": "the corrected full code",
  "explanation": "overall explanation of the fixes made",
  "topic": "short topic tag e.g. syntax, logic, null-pointer, off-by-one"
}}
If a bug is not tied to a specific line, use line_number 0.
"""
    data = await llm.generate_json(prompt, system=system)

    with get_db() as db:
        db.execute(
            """INSERT INTO debug_attempts (user_id, language, buggy_code, errors_found, fixed_code, explanation, created_at)
               VALUES (?,?,?,?,?,?,?)""",
            (
                user["id"],
                req.language,
                req.buggy_code,
                str(data.get("errors_found", [])),
                data.get("fixed_code", ""),
                data.get("explanation", ""),
                now(),
            ),
        )
    update_topic_stats(user["id"], data.get("topic", "debugging"), False)

    return data


@router.get("/history")
def history(user=Depends(get_current_user)):
    with get_db() as db:
        rows = db.execute(
            "SELECT * FROM debug_attempts WHERE user_id=? ORDER BY id DESC LIMIT 50",
            (user["id"],),
        ).fetchall()
    return [dict(r) for r in rows]


# --- Multi-Agent + RAG powered feature (additive - /analyze above is unchanged) ---

@router.post("/agentic-analyze")
async def agentic_analyze_bug(req: DebugAgenticRequest, user=Depends(get_current_user)):
    """Bug Detection -> Fix Suggestion -> Explanation agents, each grounded
    against known bug patterns retrieved via RAG, run as a pipeline instead
    of one single LLM call."""
    data = await run_debug_pipeline({"language": req.language, "buggy_code": req.buggy_code})

    with get_db() as db:
        db.execute(
            """INSERT INTO debug_attempts (user_id, language, buggy_code, errors_found, fixed_code, explanation, created_at)
               VALUES (?,?,?,?,?,?,?)""",
            (
                user["id"],
                req.language,
                req.buggy_code,
                str(data.get("errors_found", [])),
                data.get("fixed_code", ""),
                data.get("explanation", ""),
                now(),
            ),
        )
    update_topic_stats(user["id"], data.get("topic", "debugging"), False)

    return data
