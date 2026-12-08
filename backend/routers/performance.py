from fastapi import APIRouter, Depends
from auth import get_current_user
from database import get_db

router = APIRouter(prefix="/api/performance", tags=["performance"])


def _compute_user_score(db, user_id: int) -> float:
    quiz_row = db.execute(
        "SELECT COUNT(*) c, SUM(is_correct) s FROM quiz_attempts WHERE user_id=? AND is_correct IS NOT NULL",
        (user_id,),
    ).fetchone()
    practice_row = db.execute(
        "SELECT AVG(score) a, COUNT(*) c FROM practice_attempts WHERE user_id=? AND score IS NOT NULL",
        (user_id,),
    ).fetchone()
    core_row = db.execute(
        "SELECT COUNT(*) c, SUM(is_correct) s FROM core_attempts WHERE user_id=? AND is_correct IS NOT NULL",
        (user_id,),
    ).fetchone()

    quiz_pct = (quiz_row["s"] / quiz_row["c"] * 100) if quiz_row["c"] else 0
    practice_pct = (practice_row["a"] / 5 * 100) if practice_row["a"] else 0
    core_pct = (core_row["s"] / core_row["c"] * 100) if core_row["c"] else 0

    sections = [
        (quiz_pct, quiz_row["c"]),
        (practice_pct, practice_row["c"]),
        (core_pct, core_row["c"]),
    ]
    active = [pct for pct, count in sections if count]
    if active:
        return round(sum(active) / len(active), 1)
    return 0.0


@router.get("/me")
def my_performance(user=Depends(get_current_user)):
    with get_db() as db:
        quiz_row = db.execute(
            "SELECT COUNT(*) total, SUM(is_correct) correct FROM quiz_attempts WHERE user_id=? AND is_correct IS NOT NULL",
            (user["id"],),
        ).fetchone()
        practice_row = db.execute(
            "SELECT COUNT(*) total, AVG(score) avg_score FROM practice_attempts WHERE user_id=? AND score IS NOT NULL",
            (user["id"],),
        ).fetchone()
        debug_row = db.execute(
            "SELECT COUNT(*) total FROM debug_attempts WHERE user_id=?", (user["id"],)
        ).fetchone()
        core_row = db.execute(
            "SELECT COUNT(*) total, SUM(is_correct) correct FROM core_attempts WHERE user_id=? AND is_correct IS NOT NULL",
            (user["id"],),
        ).fetchone()
        weak_topics = db.execute(
            """SELECT topic, attempts, correct,
               CAST(correct AS FLOAT)/attempts AS ratio
               FROM topic_stats WHERE user_id=? AND attempts >= 1
               ORDER BY ratio ASC LIMIT 5""",
            (user["id"],),
        ).fetchall()
        strong_topics = db.execute(
            """SELECT topic, attempts, correct,
               CAST(correct AS FLOAT)/attempts AS ratio
               FROM topic_stats WHERE user_id=? AND attempts >= 1
               ORDER BY ratio DESC LIMIT 5""",
            (user["id"],),
        ).fetchall()
        overall_score = _compute_user_score(db, user["id"])

        code_row = db.execute(
            "SELECT COUNT(*) total FROM code_explanations WHERE user_id=?", (user["id"],)
        ).fetchone()

        login_row = db.execute(
            "SELECT login_count FROM users WHERE id=?", (user["id"],)
        ).fetchone()

    quiz_total = quiz_row["total"] or 0
    quiz_correct = quiz_row["correct"] or 0
    quiz_pct = round(quiz_correct / quiz_total * 100, 1) if quiz_total else 0

    practice_total = practice_row["total"] or 0
    practice_avg = practice_row["avg_score"] or 0
    practice_obtained = round(practice_avg * practice_total, 1)
    practice_max = practice_total * 5
    practice_pct = round(practice_avg / 5 * 100, 1) if practice_total else 0

    code_total = code_row["total"] or 0
    code_pct = 100 if code_total else 0

    debug_total = debug_row["total"] or 0
    debug_pct = 100 if debug_total else 0

    core_total = core_row["total"] or 0
    core_correct = core_row["correct"] or 0
    core_pct = round(core_correct / core_total * 100, 1) if core_total else 0

    section_summary = [
        {
            "section": "A - Quiz (Theory & Concepts)",
            "marks_obtained": quiz_correct,
            "max_marks": quiz_total,
            "percentage": quiz_pct,
        },
        {
            "section": "B - Practice (Coding/Implementation)",
            "marks_obtained": practice_obtained,
            "max_marks": practice_max,
            "percentage": practice_pct,
        },
        {
            "section": "C - Code Understanding",
            "marks_obtained": code_total,
            "max_marks": code_total,
            "percentage": code_pct,
        },
        {
            "section": "D - Debugging",
            "marks_obtained": debug_total,
            "max_marks": debug_total,
            "percentage": debug_pct,
        },
        {
            "section": "E - DBMS / OS / CN (Core CS)",
            "marks_obtained": core_correct,
            "max_marks": core_total,
            "percentage": core_pct,
        },
    ]

    return {
        "quiz": {
            "total_answered": quiz_row["total"] or 0,
            "correct": quiz_row["correct"] or 0,
            "accuracy_pct": round((quiz_row["correct"] or 0) / quiz_row["total"] * 100, 1)
            if quiz_row["total"]
            else 0,
        },
        "practice": {
            "total_submitted": practice_row["total"] or 0,
            "avg_score": round(practice_row["avg_score"], 2) if practice_row["avg_score"] else 0,
        },
        "debugging": {"total_sessions": debug_row["total"] or 0},
        "core_subjects": {
            "total_answered": core_total,
            "correct": core_correct,
            "accuracy_pct": core_pct,
        },
        "overall_score": overall_score,
        "weak_topics": [dict(r) for r in weak_topics if r["ratio"] < 0.7],
        "strong_topics": [dict(r) for r in strong_topics if r["ratio"] >= 0.7],
        "section_summary": section_summary,
        "login_count": login_row["login_count"] if login_row else 0,
    }


@router.get("/leaderboard")
def leaderboard(user=Depends(get_current_user)):
    with get_db() as db:
        users = db.execute("SELECT id, username FROM users").fetchall()
        board = []
        for u in users:
            score = _compute_user_score(db, u["id"])
            board.append({"username": u["username"], "score": score})
    board.sort(key=lambda x: x["score"], reverse=True)
    for i, entry in enumerate(board, start=1):
        entry["rank"] = i
    return board
