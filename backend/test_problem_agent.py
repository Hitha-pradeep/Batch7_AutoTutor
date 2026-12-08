import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import llm
import problem_agent

FAILS = []


def expect(cond, label, detail=""):
    status = "PASS" if cond else "FAIL"
    print(f"[{status}] {label}" + (f" - {detail}" if detail and not cond else ""))
    if not cond:
        FAILS.append(label)


def run(coro):
    return asyncio.get_event_loop().run_until_complete(coro)


CORRECT_TWO_SUM_JAVA = """class Solution {
    public int[] twoSum(int[] nums, int target) {
        java.util.HashMap<Integer, Integer> seen = new java.util.HashMap<>();
        for (int i = 0; i < nums.length; i++) {
            int need = target - nums[i];
            if (seen.containsKey(need)) return new int[]{seen.get(need), i};
            seen.put(nums[i], i);
        }
        return new int[0];
    }
}
"""

GOOD_CANDIDATE = {
    "title": "Two Sum",
    "description": "Given an array nums and an integer target, return indices of the two numbers that add up to target.",
    "constraints": "2 <= nums.length <= 1000",
    "topic": "arrays",
    "function_name": "twoSum",
    "params": [{"name": "nums", "type": "int[]"}, {"name": "target", "type": "int"}],
    "return_type": "int[]",
    "test_cases": [
        {"args": [[2, 7, 11, 15], 9], "output": [0, 1], "explanation": "2+7=9"},
        {"args": [[3, 2, 4], 6], "output": [1, 2], "explanation": "2+4=6"},
        {"args": [[3, 3], 6], "output": [0, 1], "explanation": "3+3=6"},
    ],
}

# One test case's stated output is wrong (should be [1,2] not [0,0])
PARTIALLY_WRONG_CANDIDATE = {
    **GOOD_CANDIDATE,
    "test_cases": [
        {"args": [[2, 7, 11, 15], 9], "output": [0, 1], "explanation": "2+7=9"},
        {"args": [[3, 2, 4], 6], "output": [0, 0], "explanation": "WRONG on purpose"},
        {"args": [[3, 3], 6], "output": [0, 1], "explanation": "3+3=6"},
    ],
}

STRUCTURALLY_BROKEN_CANDIDATE = {
    "title": "nonsense",
    "function_name": "???",
    "params": "not-a-list",
    "return_type": "not-a-type",
}


# ---------------------------------------------------------------------------
# Scenario 1: clean success on the first attempt (propose ok, verify ok)
# ---------------------------------------------------------------------------
call_log = []


async def fake_generate_json_good(prompt, system="", **kw):
    call_log.append("propose")
    return GOOD_CANDIDATE


async def fake_generate_text_good(prompt, system="", **kw):
    call_log.append("verify")
    return CORRECT_TWO_SUM_JAVA


llm.generate_json = fake_generate_json_good
llm.generate_text = fake_generate_text_good
call_log.clear()
result = run(problem_agent.generate_problem("Java", "Easy", hint=""))
expect(result["used_fallback"] is False, "s1-no-fallback", str(result))
expect(result["attempts"] == 1, "s1-one-attempt", str(result["attempts"]))
expect(len(result["test_cases"]) == 3, "s1-all-three-verified", str(result["test_cases"]))
expect(call_log == ["propose", "verify"], "s1-call-sequence", str(call_log))
print("  result:", {k: result[k] for k in ("title", "function_name", "used_fallback", "attempts")})
print("  test_cases:", result["test_cases"])


# ---------------------------------------------------------------------------
# Scenario 2: structurally broken first attempt, good second attempt
# ---------------------------------------------------------------------------
seq2 = [STRUCTURALLY_BROKEN_CANDIDATE, GOOD_CANDIDATE]


async def fake_generate_json_seq2(prompt, system="", **kw):
    call_log.append(("propose", "feedback" if "PREVIOUS attempt" in prompt else "fresh"))
    return seq2.pop(0)


llm.generate_json = fake_generate_json_seq2
llm.generate_text = fake_generate_text_good
call_log.clear()
result2 = run(problem_agent.generate_problem("Java", "Easy"))
expect(result2["used_fallback"] is False, "s2-no-fallback", str(result2))
expect(result2["attempts"] == 2, "s2-two-attempts", str(result2["attempts"]))
expect(call_log[1][1] == "feedback", "s2-second-propose-includes-feedback", str(call_log))
expect(len(result2["test_cases"]) == 3, "s2-all-three-verified")


# ---------------------------------------------------------------------------
# Scenario 3: structurally valid but one test case's stated output is wrong -
# reference solution catches it, drops that case, keeps the other 2 (>= MIN_VERIFIED=2) -> succeeds in ONE attempt with only 2 cases
# ---------------------------------------------------------------------------
async def fake_generate_json_partial(prompt, system="", **kw):
    call_log.append("propose")
    return PARTIALLY_WRONG_CANDIDATE


llm.generate_json = fake_generate_json_partial
llm.generate_text = fake_generate_text_good
call_log.clear()
result3 = run(problem_agent.generate_problem("Java", "Easy"))
expect(result3["used_fallback"] is False, "s3-no-fallback (2 verified is enough)", str(result3))
expect(result3["attempts"] == 1, "s3-one-attempt", str(result3["attempts"]))
expect(len(result3["test_cases"]) == 2, "s3-only-2-verified-cases-kept", str(result3["test_cases"]))
kept_args = [tc["args"] for tc in result3["test_cases"]]
expect([[2, 7, 11, 15], 9] in kept_args and [[3, 3], 6] in kept_args, "s3-correct-cases-kept", str(kept_args))


# ---------------------------------------------------------------------------
# Scenario 4: reference solution itself is broken (compile error) on attempt
# 1 -> should retry (not silently accept 0 verified cases as fine), succeed
# on attempt 2 with a working reference solution
# ---------------------------------------------------------------------------
text_seq4 = ["this is not valid java at all {{{", CORRECT_TWO_SUM_JAVA]


async def fake_generate_text_seq4(prompt, system="", **kw):
    call_log.append("verify")
    return text_seq4.pop(0)


llm.generate_json = fake_generate_json_good  # always propose the good candidate
llm.generate_text = fake_generate_text_seq4
call_log.clear()
result4 = run(problem_agent.generate_problem("Java", "Easy"))
expect(result4["used_fallback"] is False, "s4-no-fallback", str(result4))
expect(result4["attempts"] == 2, "s4-two-attempts-after-broken-reference", str(result4["attempts"]))
expect(len(result4["test_cases"]) == 3, "s4-all-verified-on-second-try")


# ---------------------------------------------------------------------------
# Scenario 5: every attempt fails verification -> exhausts max_attempts=2 -> fallback
# ---------------------------------------------------------------------------
async def fake_generate_json_always_partial(prompt, system="", **kw):
    call_log.append("propose")
    return PARTIALLY_WRONG_CANDIDATE  # would normally succeed with 2 verified...


async def fake_generate_text_always_broken(prompt, system="", **kw):
    call_log.append("verify")
    return "totally broken code {{{ not java at all"


llm.generate_json = fake_generate_json_always_partial
llm.generate_text = fake_generate_text_always_broken
call_log.clear()
result5 = run(problem_agent.generate_problem("Java", "Easy", max_attempts=2))
expect(result5["used_fallback"] is True, "s5-falls-back-after-exhausting-attempts", str(result5))
expect(result5["function_name"] == "sumOfTwoNumbers", "s5-fallback-is-the-known-good-problem")
expect(len(result5["test_cases"]) == 3, "s5-fallback-has-test-cases")


print("\n===== PROBLEM AGENT SUMMARY =====")
if FAILS:
    print(f"{len(FAILS)} FAILURES:", FAILS)
    sys.exit(1)
print("ALL PROBLEM AGENT CHECKS PASSED")
