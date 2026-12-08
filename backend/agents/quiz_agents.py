import re
import time

import llm

from .base import Agent, AgentContext
from .retriever_agent import format_context

_OPTION_LETTER_RE = re.compile(r"^\s*[A-Da-d][\)\.\:]\s*")


def _normalize_answer(text: str) -> str:
    text = _OPTION_LETTER_RE.sub("", str(text)).strip().lower()
    return re.sub(r"\s+", " ", text)


def _validate_quiz_payload(data: dict, question_type: str) -> bool:
    if not data.get("question") or not data.get("correct_answer"):
        return False
    if question_type == "MCQ":
        opts = data.get("options") or []
        if len(opts) == 1 and isinstance(opts[0], str):
            parts = [p.strip() for p in re.split(r"(?=[A-D]\))", opts[0]) if p.strip()]
            if len(parts) >= 2:
                opts = parts
        data["options"] = opts
        if len(opts) < 4:
            return False
        if len({_normalize_answer(o) for o in opts}) < 4:
            return False
    else:
        data["options"] = []
        if question_type == "Code Completion" and "```" not in data["question"] and "____" not in data["question"]:
            return False
    return True


class DifficultyAdapterAgent(Agent):
    """Adjusts the effective difficulty/topic guidance based on the learner's
    recent performance stats, before generation happens. No LLM call needed -
    this is a deterministic policy over stats already computed by the caller."""

    name = "difficulty_adapter"

    async def run(self, ctx: AgentContext) -> AgentContext:
        ui = ctx.user_input
        stats = ui.get("user_stats", {}) or {}
        avg_score = stats.get("avg_recent_score")
        requested_difficulty = ui.get("difficulty", "Medium")

        adjustment_note = ""
        effective_difficulty = requested_difficulty
        if avg_score is not None:
            if avg_score >= 0.85 and requested_difficulty != "Hard":
                adjustment_note = "Learner has been scoring very well recently; lean toward the harder end of this difficulty band."
            elif avg_score <= 0.4 and requested_difficulty != "Easy":
                adjustment_note = "Learner has been struggling recently; keep this clearly within the easier end of the difficulty band."

        weak_topics = stats.get("weak_topics", [])
        target_topic = ui.get("target_topic") or (weak_topics[0] if weak_topics else None)

        output = {
            "effective_difficulty": effective_difficulty,
            "adjustment_note": adjustment_note,
            "target_topic": target_topic,
        }
        self._write(ctx, output)
        ctx.blackboard["target_topic"] = target_topic
        return ctx


class QuestionGeneratorAgent(Agent):
    """Generates a quiz question, grounded in retrieved topic knowledge and
    steered by the Difficulty Adapter's output."""

    name = "question_generator"

    async def run(self, ctx: AgentContext) -> AgentContext:
        ui = ctx.user_input
        adapter = ctx.blackboard.get("difficulty_adapter", {})
        difficulty = adapter.get("effective_difficulty", ui.get("difficulty", "Medium"))
        adjustment_note = adapter.get("adjustment_note", "")
        target_topic = adapter.get("target_topic") or ui.get("target_topic", "general")
        question_type = ui.get("question_type", "MCQ")
        language = ui.get("language", "Python")
        recent_questions = ui.get("recent_questions", [])

        if question_type == "MCQ":
            type_instructions = (
                'Return "options" as a JSON array of exactly 4 SEPARATE strings, one per array element '
                '(e.g. ["A) while", "B) do-while", "C) for", "D) switch"]) - never combine them into one string.'
            )
        elif question_type == "Code Completion":
            type_instructions = (
                'Return "options" as an empty array []. The "question" field MUST contain a short code '
                "snippet wrapped in triple backticks with a blank marked as ____ that the learner fills in. "
                'Put the exact text that fills the blank in "correct_answer".'
            )
        else:
            type_instructions = 'Return "options" as an empty array []. Put the expected answer text in "correct_answer".'

        avoid_block = ""
        if recent_questions:
            joined = "\n".join(f"- {q[:150]}" for q in recent_questions)
            avoid_block = f"\nDo NOT repeat or closely resemble any of these recently asked questions:\n{joined}\n"

        system = (
            "You are a Question Generator agent creating quiz questions. "
            "Always respond with STRICT JSON only, no prose, no markdown fences."
        )
        prompt = f"""Generate ONE {question_type} quiz question for {language}, at {difficulty} difficulty.
The question MUST specifically be about this topic: {target_topic}.
{adjustment_note}
{avoid_block}
Relevant concept notes from the knowledge base:
{format_context(ctx.retrieved)}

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
            if _validate_quiz_payload(candidate, question_type) and candidate.get("question") not in recent_questions:
                data = candidate
                break
            seed += 977
        if data is None:
            data = {"question": "", "options": [], "correct_answer": "", "explanation": "", "topic": target_topic,
                     "generation_failed": True}
        self._write(ctx, data)
        return ctx


class EvaluatorAgent(Agent):
    """Quiz-page Evaluator Agent: checks the learner's answer against the
    known-correct answer and gives feedback. Grades deterministically for
    closed question types (no risk of the model hallucinating a different
    'correct' answer); uses the LLM only for open-ended matching."""

    name = "evaluator_agent"

    async def run(self, ctx: AgentContext) -> AgentContext:
        ui = ctx.user_input
        question_type = ui.get("question_type", "")
        correct_answer = ui.get("correct_answer", "")
        user_answer = ui.get("user_answer", "")

        if question_type in ("MCQ", "True/False"):
            is_correct = _normalize_answer(user_answer) == _normalize_answer(correct_answer)
            feedback = "That's right." if is_correct else f"Not quite - the correct answer is {correct_answer}."
            data = {"is_correct": is_correct, "feedback": feedback}
        else:
            system = (
                "You are a strict but fair grader. The correct answer is already known - your only job is "
                "to judge whether the student's answer matches it (allowing equivalent phrasing). Never state "
                "a different answer than the one provided as correct. Respond with STRICT JSON only."
            )
            prompt = f"""Question: {ui.get('question', '')}
The verified correct answer is: {correct_answer}
Student's answer: {user_answer}

Relevant concept notes from the knowledge base:
{format_context(ctx.retrieved)}

Return strict JSON:
{{"is_correct": true/false, "feedback": "1-3 sentence explanation tailored to the student's answer, consistent with the verified correct answer above"}}
"""
            result = await llm.generate_json(prompt, system=system)
            data = {"is_correct": bool(result.get("is_correct", False)), "feedback": result.get("feedback", "")}

        self._write(ctx, data)
        return ctx
