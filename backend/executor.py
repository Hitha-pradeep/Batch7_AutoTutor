"""
Local, offline code execution for Practice & Evaluation.

Every generated problem is a single function to implement (like LeetCode) -
no stdin/stdout, no main(). A hidden driver (see judge.py) that calls that
function directly with each test case's arguments is appended after the
learner's code, and the combined source is compiled/run once per
submission:

  - Python : run the combined script directly with the python interpreter.
  - C      : compile with gcc, run the resulting binary.
  - C++    : compile with g++, run the resulting binary.
  - Java   : compile with javac (learner's `class Solution` + our generated
             `public class Main` in one file), run it.

No internet access and no third-party judge service is used - this only
shells out to toolchains that are expected to already be installed locally
(python, gcc/g++, javac/java on PATH). If a toolchain is missing, that is
reported back as a clear per-test error instead of crashing the request.
"""
import os
import shutil
import subprocess
import sys
import tempfile

import judge

RUN_TIMEOUT = 10       # seconds allowed for the WHOLE run (all test cases combined - see run_function_tests)
COMPILE_TIMEOUT = 20    # seconds allowed for compilation

_SOURCE_EXT = {"Python": "py", "C": "c", "C++": "cpp"}


def _run_process(cmd, cwd, input_text, timeout):
    """Run a subprocess, returning (returncode, stdout, stderr).
    returncode is None on timeout or if the toolchain itself is missing."""
    try:
        proc = subprocess.run(
            cmd,
            cwd=cwd,
            input=input_text,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return proc.returncode, proc.stdout, proc.stderr
    except subprocess.TimeoutExpired:
        return None, "", "Time Limit Exceeded"
    except FileNotFoundError:
        return None, "", (
            f"Required toolchain not found on PATH for this language: {cmd[0]}. "
            "Make sure it is installed and on PATH."
        )


def _compile(language, src_path, workdir):
    """Returns (run_cmd, compile_error). run_cmd is a list ready for subprocess."""
    if language == "Python":
        return [sys.executable, src_path], None

    if language == "C":
        exe = os.path.join(workdir, "prog.exe" if os.name == "nt" else "prog")
        rc, out, err = _run_process(["gcc", src_path, "-O2", "-o", exe], workdir, "", COMPILE_TIMEOUT)
        if rc != 0:
            return None, (err or out or "Compilation failed").strip()
        return [exe], None

    if language == "C++":
        exe = os.path.join(workdir, "prog.exe" if os.name == "nt" else "prog")
        rc, out, err = _run_process(["g++", src_path, "-O2", "-std=c++17", "-o", exe], workdir, "", COMPILE_TIMEOUT)
        if rc != 0:
            return None, (err or out or "Compilation failed").strip()
        return [exe], None

    if language == "Java":
        rc, out, err = _run_process(["javac", src_path], workdir, "", COMPILE_TIMEOUT)
        if rc != 0:
            return None, (err or out or "Compilation failed").strip()
        return ["java", "-cp", workdir, "Main"], None

    return None, f"Unsupported language: {language}"


def run_function_tests(language, code, function_spec, test_cases, timeout=RUN_TIMEOUT):
    """
    function_spec: {"function_name": str, "params": [{"name","type"}], "return_type": str}
    test_cases: list of {"args": [...], "output": ..., "explanation": str} -
    already type-checked/coerced Python-native values (see
    judge.sanitize_test_cases).

    Builds the hidden driver (never shown to the learner), appends it after
    their code, and compiles/runs the combined source ONCE for every test
    case in the submission (each result line is tagged with a marker so one
    crashing/wrong test case can't corrupt or hide the others). Returns a
    list of dicts: {input, expected, actual, passed, error}.
    """
    if not test_cases:
        return []

    function_name = function_spec["function_name"]
    params = function_spec["params"]
    return_type = function_spec["return_type"]

    display_inputs = [judge.format_call(params, tc["args"]) for tc in test_cases]
    expected_strs = [judge.format_value(tc["output"], return_type) for tc in test_cases]

    driver = judge.build_driver(language, function_name, params, return_type, test_cases)
    full_source = judge.assemble_source(language, code or "", driver)

    workdir = tempfile.mkdtemp(prefix="autotutor_run_")
    try:
        filename = "Main.java" if language == "Java" else f"solution.{_SOURCE_EXT.get(language, 'txt')}"
        src_path = os.path.join(workdir, filename)
        with open(src_path, "w", encoding="utf-8") as f:
            f.write(full_source)

        run_cmd, compile_error = _compile(language, src_path, workdir)

        if compile_error:
            return [
                {"input": display_inputs[i], "expected": expected_strs[i], "actual": "",
                 "passed": False, "error": compile_error[:2000]}
                for i in range(len(test_cases))
            ]

        # No stdin needed - all test data is baked into the driver as
        # literals. One combined run covers every test case in this
        # submission (bounded by a single timeout - see note below).
        rc, out, err = _run_process(run_cmd, workdir, "", timeout)
        parsed = judge.parse_marker_output(out or "")

        results = []
        for i in range(len(test_cases)):
            entry = parsed.get(i)
            if entry is None:
                # Never reached (crashed/hung before this test's line was
                # printed) - a hang bounds the *whole* run to one timeout
                # rather than one per case, so we lose which case specifically
                # hung, but nothing can run past `timeout` seconds total.
                if rc is None:
                    msg = "Time Limit Exceeded"
                else:
                    msg = (err or "").strip()[:500] or (
                        "No output produced for this test case - a previous "
                        "test case may have crashed the whole program."
                    )
                results.append({
                    "input": display_inputs[i], "expected": expected_strs[i],
                    "actual": "", "passed": False, "error": msg,
                })
                continue

            status, payload = entry
            if status == "ERR":
                results.append({
                    "input": display_inputs[i], "expected": expected_strs[i],
                    "actual": "", "passed": False, "error": payload[:500],
                })
            else:
                passed = payload == expected_strs[i]
                results.append({
                    "input": display_inputs[i], "expected": expected_strs[i],
                    "actual": payload, "passed": passed, "error": "",
                })
        return results
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
