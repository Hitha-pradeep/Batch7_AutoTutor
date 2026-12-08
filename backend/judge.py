"""
Function-signature based judging (LeetCode-style) for Practice & Evaluation.

Instead of a stdin-in/stdout-out program, the learner is given just a
function stub for the language they picked - the same shape as LeetCode's
editor gives you: no main(), no reading input, just the function body to
fill in.

A hidden driver (never shown to the learner) is generated locally and
appended after their code, deterministically, from a validated function
spec (name, typed params, typed return). It is compiled/run together with
the learner's code and calls their function directly with each test
case's arguments, printing one marker-tagged, canonically-formatted line
per test case. That's compared against an expected string computed the
same way on this side. No network access and no LLM involvement in the
driver itself, so it can never be broken by a small model's mistakes -
only the problem's *content* (title/params/test data) comes from the LLM;
the judging mechanics are fixed Python code.
"""
import re

# ---------------------------------------------------------------------------
# Canonical type system - kept deliberately small (scalars + 1-D arrays of
# them) so a small local model has a realistic chance of using it correctly,
# and so every language below can represent every type without ambiguity.
# ---------------------------------------------------------------------------

SCALAR_TYPES = ("int", "long", "double", "boolean", "string")
ARRAY_TYPES = tuple(f"{t}[]" for t in SCALAR_TYPES)
SUPPORTED_TYPES = SCALAR_TYPES + ARRAY_TYPES

MARKER = "@@AUTOTUTOR_TC@@"
_MARKER_RE = re.compile(re.escape(MARKER) + r"(\d+)@@(OK|ERR)@@(.*)$")

_IDENT_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")

# Keywords across Python/Java/C/C++ combined, plus "main" (our driver always
# defines its own main/entry point) - rejecting these as a function or param
# name keeps the generated source from ever colliding with language syntax.
_RESERVED = {
    "false", "none", "true", "and", "as", "assert", "async", "await", "break",
    "class", "continue", "def", "del", "elif", "else", "except", "finally",
    "for", "from", "global", "if", "import", "in", "is", "lambda", "nonlocal",
    "not", "or", "pass", "raise", "return", "try", "while", "with", "yield",
    "abstract", "assert", "boolean", "byte", "case", "catch", "char", "const",
    "default", "do", "double", "enum", "extends", "final", "float", "goto",
    "implements", "instanceof", "int", "interface", "long", "native", "new",
    "package", "private", "protected", "public", "short", "static", "strictfp",
    "super", "switch", "synchronized", "this", "throw", "throws", "transient",
    "void", "volatile", "var", "record",
    "auto", "extern", "inline", "register", "restrict", "signed", "sizeof",
    "struct", "typedef", "union", "unsigned", "namespace", "template",
    "virtual", "using", "delete", "bool", "nullptr", "operator", "friend",
    "typename", "explicit", "mutable", "wchar_t", "compl", "asm",
    "main",
}


def is_array(type_):
    return type_.endswith("[]")


def element_type(array_type):
    return array_type[:-2]


def _is_valid_identifier(name):
    return bool(_IDENT_RE.match(name or "")) and name.lower() not in _RESERVED


# ---------------------------------------------------------------------------
# Deterministic, always-valid fallback problem - used whenever the small
# local model's structured output can't be trusted (bad/missing function
# signature, or no test case survives type-checking). Falls back to a
# complete, internally consistent problem rather than mixing a validated
# signature with an LLM description that might not actually match it.
# ---------------------------------------------------------------------------

FALLBACK_SPEC = {
    "function_name": "sumOfTwoNumbers",
    "params": [{"name": "a", "type": "int"}, {"name": "b", "type": "int"}],
    "return_type": "int",
}
FALLBACK_TEST_CASES = [
    {"args": [3, 4], "output": 7, "explanation": "3 + 4 = 7"},
    {"args": [-1, -2], "output": -3, "explanation": "-1 + -2 = -3"},
    {"args": [0, 0], "output": 0, "explanation": "0 + 0 = 0"},
]
FALLBACK_TITLE = "Sum of Two Numbers"
FALLBACK_DESCRIPTION = "Given two integers a and b, return their sum."
FALLBACK_CONSTRAINTS = "-10^9 <= a, b <= 10^9"
FALLBACK_TOPIC = "basics"


# ---------------------------------------------------------------------------
# Validation / sanitizing of what the LLM returned
# ---------------------------------------------------------------------------

def validate_function_spec(data):
    """Returns (function_name, params, return_type) or None if the shape is
    unusable and the caller should fall back entirely."""
    if not isinstance(data, dict):
        return None
    function_name = str(data.get("function_name", "") or "").strip()
    raw_params = data.get("params", [])
    return_type = str(data.get("return_type", "") or "").strip()

    if not _is_valid_identifier(function_name):
        return None
    if return_type not in SUPPORTED_TYPES:
        return None
    if not isinstance(raw_params, list) or not raw_params:
        return None

    params = []
    seen = set()
    for p in raw_params:
        if not isinstance(p, dict):
            return None
        pname = str(p.get("name", "") or "").strip()
        ptype = str(p.get("type", "") or "").strip()
        if not _is_valid_identifier(pname) or pname in seen:
            return None
        if ptype not in SUPPORTED_TYPES:
            return None
        seen.add(pname)
        params.append({"name": pname, "type": ptype})

    if not params:
        return None
    return function_name, params, return_type


def _coerce_scalar(value, type_):
    """Best-effort coercion of a JSON-native value to the target canonical
    scalar type. Raises (ValueError, TypeError) if it can't be made to fit."""
    if type_ in ("int", "long"):
        if isinstance(value, bool):
            raise ValueError("bool given for numeric type")
        if isinstance(value, (int, float)):
            return int(value)
        if isinstance(value, str) and re.match(r"^-?\d+$", value.strip()):
            return int(value.strip())
        raise ValueError(f"cannot coerce {value!r} to {type_}")
    if type_ == "double":
        if isinstance(value, bool):
            raise ValueError("bool given for numeric type")
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, str):
            return float(value.strip())
        raise ValueError(f"cannot coerce {value!r} to double")
    if type_ == "boolean":
        if isinstance(value, bool):
            return value
        if isinstance(value, str) and value.strip().lower() in ("true", "false"):
            return value.strip().lower() == "true"
        raise ValueError(f"cannot coerce {value!r} to boolean")
    if type_ == "string":
        if isinstance(value, str):
            return value
        raise ValueError(f"cannot coerce {value!r} to string")
    raise ValueError(f"unknown scalar type {type_}")


def _coerce_value(value, type_):
    if is_array(type_):
        elem = element_type(type_)
        if not isinstance(value, list):
            raise ValueError(f"expected a list for {type_}, got {value!r}")
        return [_coerce_scalar(v, elem) for v in value]
    return _coerce_scalar(value, type_)


def sanitize_test_cases(raw_cases, params, return_type, max_cases):
    """Coerce whatever the LLM returned into a clean list of
    {args: [...], output: ..., explanation: str} using validated types,
    dropping any case that doesn't fit (defensive against a small local
    model omitting args, mismatching arity, or writing text where a number
    belongs)."""
    cases = []
    if not isinstance(raw_cases, list):
        return cases
    for tc in raw_cases[:max_cases]:
        if not isinstance(tc, dict):
            continue
        raw_args = tc.get("args", [])
        if not isinstance(raw_args, list) or len(raw_args) != len(params):
            continue
        try:
            args = [_coerce_value(a, p["type"]) for a, p in zip(raw_args, params)]
            output = _coerce_value(tc.get("output"), return_type)
        except (ValueError, TypeError):
            continue
        cases.append({
            "args": args,
            "output": output,
            "explanation": str(tc.get("explanation", "") or ""),
        })
    return cases


# ---------------------------------------------------------------------------
# Canonical value formatting - used for BOTH the human-readable "Input:" /
# "Output:" example text shown in the UI AND the expected string each
# language driver's printed output is compared against, so there is only
# ever one formatting rule to keep in sync across five places (this file +
# 4 language drivers below).
# ---------------------------------------------------------------------------

def _quote_literal(s):
    """Double-quoted, escaped text - used both to embed a string value as a
    source-code literal argument, and to render a string value in output.
    Only backslash/quote/newline/tab/CR are escaped (deliberately not full
    JSON/unicode escaping) so every language's driver can implement the
    exact same rule with a trivial loop."""
    out = ['"']
    for ch in s:
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\t":
            out.append("\\t")
        elif ch == "\r":
            out.append("\\r")
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def _format_double(x):
    s = f"{float(x):.6f}"
    s = s.rstrip("0")
    if s.endswith("."):
        s += "0"
    return s


def format_scalar(value, type_):
    if type_ == "string":
        return _quote_literal(value)
    if type_ == "boolean":
        return "true" if value else "false"
    if type_ == "double":
        return _format_double(value)
    return str(int(value))


def format_value(value, type_):
    if is_array(type_):
        elem = element_type(type_)
        return "[" + ", ".join(format_scalar(v, elem) for v in value) + "]"
    return format_scalar(value, type_)


def format_call(params, args):
    """'nums = [2, 7, 11, 15], target = 9' - the LeetCode-style example
    input line."""
    return ", ".join(f"{p['name']} = {format_value(a, p['type'])}" for p, a in zip(params, args))


def parse_marker_output(text):
    """Pull {test_index: (status, payload)} out of a driver's stdout,
    ignoring any other lines (e.g. the learner's own debug prints) - a test
    case's line is only ever missing if the process crashed/hung before
    reaching it."""
    result = {}
    for line in (text or "").splitlines():
        m = _MARKER_RE.match(line)
        if m:
            result[int(m.group(1))] = (m.group(2), m.group(3))
    return result


# ---------------------------------------------------------------------------
# Per-language type-name tables
# ---------------------------------------------------------------------------

_JAVA_TYPE = {"int": "int", "long": "long", "double": "double", "boolean": "boolean", "string": "String"}
_CPP_TYPE = {"int": "int", "long": "long long", "double": "double", "boolean": "bool", "string": "string"}
_C_TYPE = {"int": "int", "long": "long long", "double": "double", "boolean": "bool", "string": "char*"}
_CPP_SUFFIX = {"int": "Int", "long": "Long", "double": "Double", "boolean": "Bool", "string": "String"}
_JAVA_ARR_FMT_FN = {
    "int": "atFmtArrInt", "long": "atFmtArrLong", "double": "atFmtArrDouble",
    "boolean": "atFmtArrBool", "string": "atFmtArrString",
}


def _java_type_string(type_):
    if is_array(type_):
        return _JAVA_TYPE[element_type(type_)] + "[]"
    return _JAVA_TYPE[type_]


def _cpp_type_string(type_, as_ref=False):
    if is_array(type_):
        base = f"vector<{_CPP_TYPE[element_type(type_)]}>"
        return (base + "&") if as_ref else base
    return _CPP_TYPE[type_]


def _literal(value, type_, language):
    """Render `value` (already coerced to canonical `type_`) as a source
    literal for `language` - used to embed test-case arguments directly
    into the hidden driver's calls. Arrays for C are NOT handled here (C
    needs a pointer+size pair built specially - see _c_arg_exprs)."""
    if is_array(type_):
        elem = element_type(type_)
        elems = ", ".join(_literal(v, elem, language) for v in value)
        if language == "Java":
            return f"new {_JAVA_TYPE[elem]}[]{{{elems}}}"
        if language == "C++":
            return f"vector<{_CPP_TYPE[elem]}>{{{elems}}}"
        if language == "Python":
            return f"[{elems}]"
        raise ValueError("C array literals are built specially - see _c_arg_exprs")

    if type_ == "int":
        return str(int(value))
    if type_ == "long":
        if language == "Java":
            return f"{int(value)}L"
        if language in ("C", "C++"):
            return f"{int(value)}LL"
        return str(int(value))
    if type_ == "double":
        s = repr(float(value))
        if "." not in s and "e" not in s and "E" not in s:
            s += ".0"
        return s
    if type_ == "boolean":
        if language == "Python":
            return "True" if value else "False"
        return "true" if value else "false"
    if type_ == "string":
        return _quote_literal(value)
    raise ValueError(f"unsupported literal: {value!r} {type_} {language}")


# ---------------------------------------------------------------------------
# Starter code (shown to the learner) - deterministic, LeetCode-shaped,
# built entirely from the validated function spec so it is never at the
# mercy of a small model's code-formatting mistakes.
# ---------------------------------------------------------------------------

def _default_scalar_literal(type_, language):
    if type_ == "int":
        return "0"
    if type_ == "long":
        if language == "Java":
            return "0L"
        if language in ("C", "C++"):
            return "0LL"
        return "0"
    if type_ == "double":
        return "0.0"
    if type_ == "boolean":
        return "False" if language == "Python" else "false"
    if type_ == "string":
        return '""'
    raise ValueError(type_)


def _default_return(return_type, language):
    if language == "Python":
        return "[]" if is_array(return_type) else _default_scalar_literal(return_type, "Python")
    if language == "Java":
        if is_array(return_type):
            return f"new {_JAVA_TYPE[element_type(return_type)]}[0]"
        return _default_scalar_literal(return_type, "Java")
    if language == "C++":
        return "{}" if is_array(return_type) else _default_scalar_literal(return_type, "C++")
    if language == "C":
        if is_array(return_type):
            return None  # signals: emit `*returnSize = 0; return NULL;`
        if return_type == "string":
            return "NULL"
        return _default_scalar_literal(return_type, "C")
    raise ValueError(language)


def _build_c_starter(function_name, params, return_type):
    param_parts = []
    for p in params:
        if is_array(p["type"]):
            elem = element_type(p["type"])
            ptr = "char**" if elem == "string" else f"{_C_TYPE[elem]}*"
            param_parts.append(f"{ptr} {p['name']}")
            param_parts.append(f"int {p['name']}Size")
        else:
            param_parts.append(f"{_C_TYPE[p['type']]} {p['name']}")

    needs_bool = any(p["type"] in ("boolean", "boolean[]") for p in params) or return_type in ("boolean", "boolean[]")
    includes = ["#include <stdio.h>", "#include <stdlib.h>", "#include <string.h>"]
    if needs_bool:
        includes.append("#include <stdbool.h>")

    if is_array(return_type):
        elem = element_type(return_type)
        ret_ptr = "char**" if elem == "string" else f"{_C_TYPE[elem]}*"
        param_parts.append("int* returnSize")
        signature = f"{ret_ptr} {function_name}({', '.join(param_parts)})"
        body = (
            "    // TODO: write your code here\n"
            "    // The returned array must be malloc'ed - the caller frees it.\n"
            "    *returnSize = 0;\n"
            "    return NULL;\n"
        )
    else:
        signature = f"{_C_TYPE[return_type]} {function_name}({', '.join(param_parts)})"
        body = f"    // TODO: write your code here\n    return {_default_return(return_type, 'C')};\n"

    return "\n".join(includes) + "\n\n" + signature + " {\n" + body + "}\n"


def build_starter_code(language, function_name, params, return_type):
    if language == "Python":
        arg_list = ", ".join(p["name"] for p in params)
        ret = _default_return(return_type, "Python")
        return f"def {function_name}({arg_list}):\n    # TODO: write your code here\n    return {ret}\n"

    if language == "Java":
        arg_list = ", ".join(f"{_java_type_string(p['type'])} {p['name']}" for p in params)
        jret = _java_type_string(return_type)
        ret = _default_return(return_type, "Java")
        return (
            "class Solution {\n"
            f"    public {jret} {function_name}({arg_list}) {{\n"
            "        // TODO: write your code here\n"
            f"        return {ret};\n"
            "    }\n"
            "}\n"
        )

    if language == "C++":
        arg_list = ", ".join(f"{_cpp_type_string(p['type'], as_ref=True)} {p['name']}" for p in params)
        cret = _cpp_type_string(return_type)
        ret = _default_return(return_type, "C++")
        return (
            "#include <vector>\n"
            "#include <string>\n"
            "using namespace std;\n\n"
            "class Solution {\n"
            "public:\n"
            f"    {cret} {function_name}({arg_list}) {{\n"
            "        // TODO: write your code here\n"
            f"        return {ret};\n"
            "    }\n"
            "};\n"
        )

    if language == "C":
        return _build_c_starter(function_name, params, return_type)

    raise ValueError(f"Unsupported language: {language}")


# ---------------------------------------------------------------------------
# Hidden driver (never shown to the learner) - calls their function
# directly with each test case's arguments and prints one marker-tagged,
# canonically-formatted line per case.
# ---------------------------------------------------------------------------

def _python_driver(function_name, params, return_type, test_cases):
    lines = [
        "def atFmtDouble(x):",
        "    s = ('%.6f' % x).rstrip('0')",
        "    if s.endswith('.'):",
        "        s += '0'",
        "    return s",
        "",
        "def atQuote(s):",
        "    out = ['\"']",
        "    for ch in s:",
        "        if ch == chr(92) or ch == chr(34):",
        "            out.append(chr(92)); out.append(ch)",
        "        elif ch == chr(10):",
        "            out.append(chr(92) + 'n')",
        "        elif ch == chr(9):",
        "            out.append(chr(92) + 't')",
        "        elif ch == chr(13):",
        "            out.append(chr(92) + 'r')",
        "        else:",
        "            out.append(ch)",
        "    out.append('\"')",
        "    return ''.join(out)",
        "",
        "def atFmtScalar(v, t):",
        "    if t == 'string':",
        "        return atQuote(v)",
        "    if t == 'boolean':",
        "        return 'true' if v else 'false'",
        "    if t == 'double':",
        "        return atFmtDouble(v)",
        "    return str(int(v))",
        "",
        "def atFmtValue(v, t):",
        "    if t.endswith('[]'):",
        "        et = t[:-2]",
        "        return '[' + ', '.join(atFmtScalar(e, et) for e in v) + ']'",
        "    return atFmtScalar(v, t)",
        "",
    ]
    for i, tc in enumerate(test_cases):
        arg_exprs = [_literal(a, p["type"], "Python") for p, a in zip(params, tc["args"])]
        call = f"{function_name}({', '.join(arg_exprs)})"
        lines.append("try:")
        lines.append(f"    _at_r = {call}")
        lines.append(f"    print('{MARKER}{i}@@OK@@' + atFmtValue(_at_r, '{return_type}'), flush=True)")
        lines.append("except Exception as _at_e:")
        lines.append("    _at_msg = str(_at_e).replace(chr(10), ' ')")
        lines.append(f"    print('{MARKER}{i}@@ERR@@' + _at_msg, flush=True)")
    return "\n".join(lines) + "\n"


def _java_format_expr(var, type_):
    if type_ in ("int", "long"):
        return f"String.valueOf({var})"
    if type_ == "double":
        return f"atFmtDouble({var})"
    if type_ == "boolean":
        return f"({var} ? \"true\" : \"false\")"
    if type_ == "string":
        return f"atQuote({var})"
    if is_array(type_):
        return f"{_JAVA_ARR_FMT_FN[element_type(type_)]}({var})"
    raise ValueError(type_)


def _java_driver(function_name, params, return_type, test_cases):
    lines = ["class Main {"]
    lines += [
        "    static String atFmtDouble(double x) {",
        "        String s = String.format(\"%.6f\", x);",
        "        while (s.endsWith(\"0\")) s = s.substring(0, s.length() - 1);",
        "        if (s.endsWith(\".\")) s = s + \"0\";",
        "        return s;",
        "    }",
        "    static String atQuote(String s) {",
        "        StringBuilder sb = new StringBuilder();",
        "        sb.append('\"');",
        "        for (int i = 0; i < s.length(); i++) {",
        "            char c = s.charAt(i);",
        "            if (c == '\\\\' || c == '\"') { sb.append('\\\\'); sb.append(c); }",
        "            else if (c == '\\n') sb.append(\"\\\\n\");",
        "            else if (c == '\\t') sb.append(\"\\\\t\");",
        "            else if (c == '\\r') sb.append(\"\\\\r\");",
        "            else sb.append(c);",
        "        }",
        "        sb.append('\"');",
        "        return sb.toString();",
        "    }",
    ]
    for elem, jtype in _JAVA_TYPE.items():
        fn = _JAVA_ARR_FMT_FN[elem]
        lines.append(f"    static String {fn}({jtype}[] a) {{")
        lines.append("        StringBuilder sb = new StringBuilder();")
        lines.append("        sb.append('[');")
        lines.append("        for (int i = 0; i < a.length; i++) {")
        lines.append("            if (i > 0) sb.append(\", \");")
        if elem == "string":
            lines.append("            sb.append(atQuote(a[i]));")
        elif elem == "double":
            lines.append("            sb.append(atFmtDouble(a[i]));")
        elif elem == "boolean":
            lines.append("            sb.append(a[i] ? \"true\" : \"false\");")
        else:
            lines.append("            sb.append(a[i]);")
        lines.append("        }")
        lines.append("        sb.append(']');")
        lines.append("        return sb.toString();")
        lines.append("    }")

    jret = _java_type_string(return_type)
    fmt_expr = _java_format_expr("r", return_type)
    lines.append("    public static void main(String[] args) {")
    lines.append("        Solution sol = new Solution();")
    for i, tc in enumerate(test_cases):
        arg_exprs = [_literal(a, p["type"], "Java") for p, a in zip(params, tc["args"])]
        call = f"sol.{function_name}({', '.join(arg_exprs)})"
        lines.append("        try {")
        lines.append(f"            {jret} r = {call};")
        lines.append(f"            System.out.println(\"{MARKER}{i}@@OK@@\" + {fmt_expr});")
        lines.append("        } catch (Throwable e) {")
        lines.append("            String msg = String.valueOf(e).replace(\"\\n\", \" \");")
        lines.append(f"            System.out.println(\"{MARKER}{i}@@ERR@@\" + msg);")
        lines.append("        }")
    lines.append("    }")
    lines.append("}")
    return "\n".join(lines) + "\n"


def _cpp_format_expr(var, type_):
    if type_ in ("int", "long"):
        return f"to_string({var})"
    if type_ == "double":
        return f"atFmtDouble({var})"
    if type_ == "boolean":
        return f"(string({var} ? \"true\" : \"false\"))"
    if type_ == "string":
        return f"atQuote({var})"
    if is_array(type_):
        return f"atFmtArr{_CPP_SUFFIX[element_type(type_)]}({var})"
    raise ValueError(type_)


def _cpp_driver(function_name, params, return_type, test_cases):
    lines = [
        "#include <iostream>",
        "#include <sstream>",
        "#include <iomanip>",
        "#include <string>",
        "#include <vector>",
        "using namespace std;",
        "",
        "static string atFmtDouble(double x) {",
        "    ostringstream oss;",
        "    oss << fixed << setprecision(6) << x;",
        "    string s = oss.str();",
        "    while (!s.empty() && s.back() == '0') s.pop_back();",
        "    if (!s.empty() && s.back() == '.') s.push_back('0');",
        "    return s;",
        "}",
        "static string atQuote(const string& s) {",
        "    string out;",
        "    out.push_back('\"');",
        "    for (char c : s) {",
        "        if (c == '\\\\' || c == '\"') { out.push_back('\\\\'); out.push_back(c); }",
        "        else if (c == '\\n') out += \"\\\\n\";",
        "        else if (c == '\\t') out += \"\\\\t\";",
        "        else if (c == '\\r') out += \"\\\\r\";",
        "        else out.push_back(c);",
        "    }",
        "    out.push_back('\"');",
        "    return out;",
        "}",
    ]
    for elem in SCALAR_TYPES:
        suffix = _CPP_SUFFIX[elem]
        cpptype = _CPP_TYPE[elem]
        lines.append(f"static string atFmtArr{suffix}(const vector<{cpptype}>& a) {{")
        lines.append("    string out;")
        lines.append("    out.push_back('[');")
        lines.append("    for (size_t i = 0; i < a.size(); i++) {")
        lines.append("        if (i > 0) out += \", \";")
        if elem == "string":
            lines.append("        out += atQuote(a[i]);")
        elif elem == "double":
            lines.append("        out += atFmtDouble(a[i]);")
        elif elem == "boolean":
            lines.append("        out += (a[i] ? \"true\" : \"false\");")
        else:
            lines.append("        out += to_string(a[i]);")
        lines.append("    }")
        lines.append("    out.push_back(']');")
        lines.append("    return out;")
        lines.append("}")

    cret = _cpp_type_string(return_type)
    fmt_expr = _cpp_format_expr("r", return_type)
    lines.append("int main() {")
    lines.append("    Solution sol;")
    for i, tc in enumerate(test_cases):
        lines.append("    try {")
        call_args = []
        for j, (p, a) in enumerate(zip(params, tc["args"])):
            if is_array(p["type"]):
                # Array params are declared `vector<T>&` (matching real
                # LeetCode C++ signatures), and a non-const reference can't
                # bind to a temporary rvalue - so give each array argument
                # a named local variable first, then pass that.
                var = f"_arg{i}_{j}"
                lines.append(f"        {_cpp_type_string(p['type'])} {var} = {_literal(a, p['type'], 'C++')};")
                call_args.append(var)
            else:
                call_args.append(_literal(a, p["type"], "C++"))
        call = f"sol.{function_name}({', '.join(call_args)})"
        lines.append(f"        {cret} r = {call};")
        lines.append(f"        cout << \"{MARKER}{i}@@OK@@\" << {fmt_expr} << endl;")
        lines.append("    } catch (const exception& e) {")
        lines.append("        string msg = e.what();")
        lines.append("        for (auto& ch : msg) if (ch == '\\n') ch = ' ';")
        lines.append(f"        cout << \"{MARKER}{i}@@ERR@@\" << msg << endl;")
        lines.append("    } catch (...) {")
        lines.append(f"        cout << \"{MARKER}{i}@@ERR@@unknown error\" << endl;")
        lines.append("    }")
    lines.append("    return 0;")
    lines.append("}")
    return "\n".join(lines) + "\n"


def _c_arg_exprs(params, args):
    """One C expression per *C-level* argument - array params expand to two
    (a compound-literal array, then its size), matching real LeetCode C
    signatures."""
    exprs = []
    for p, a in zip(params, args):
        if is_array(p["type"]):
            elem = element_type(p["type"])
            if elem == "string":
                items = ", ".join(_literal(v, "string", "C") for v in a)
                exprs.append(f"(char*[]){{{items}}}")
            else:
                items = ", ".join(_literal(v, elem, "C") for v in a)
                exprs.append(f"({_C_TYPE[elem]}[]){{{items}}}")
            exprs.append(str(len(a)))
        else:
            exprs.append(_literal(a, p["type"], "C"))
    return exprs


def _c_driver(function_name, params, return_type, test_cases):
    lines = [
        "static void atFmtDouble(double x, char* buf) {",
        "    sprintf(buf, \"%.6f\", x);",
        "    int len = (int)strlen(buf);",
        "    while (len > 0 && buf[len-1] == '0') { buf[--len] = 0; }",
        "    if (len > 0 && buf[len-1] == '.') { buf[len] = '0'; buf[len+1] = 0; }",
        "}",
        "static void atEscPrint(const char* s) {",
        "    putchar('\"');",
        "    for (const char* p = s; *p; p++) {",
        "        if (*p == '\\\\' || *p == '\"') { putchar('\\\\'); putchar(*p); }",
        "        else if (*p == '\\n') { printf(\"\\\\n\"); }",
        "        else if (*p == '\\t') { printf(\"\\\\t\"); }",
        "        else if (*p == '\\r') { printf(\"\\\\r\"); }",
        "        else putchar(*p);",
        "    }",
        "    putchar('\"');",
        "}",
        "int main(void) {",
    ]
    for i, tc in enumerate(test_cases):
        arg_exprs = _c_arg_exprs(params, tc["args"])
        lines.append("    {")
        call = f"{function_name}({', '.join(arg_exprs)}"
        if is_array(return_type):
            lines.append("        int rs;")
            call += ", &rs)"
        else:
            call += ")"

        if is_array(return_type):
            elem = element_type(return_type)
            ctype = "char*" if elem == "string" else _C_TYPE[elem]
            lines.append(f"        {ctype}* r = {call};")
            lines.append(f"        printf(\"{MARKER}{i}@@OK@@[\");")
            lines.append("        for (int _k = 0; _k < rs; _k++) {")
            lines.append("            if (_k > 0) printf(\", \");")
            if elem == "string":
                lines.append("            atEscPrint(r[_k]);")
            elif elem == "double":
                lines.append("            { char _b[64]; atFmtDouble(r[_k], _b); printf(\"%s\", _b); }")
            elif elem == "boolean":
                lines.append("            printf(\"%s\", r[_k] ? \"true\" : \"false\");")
            elif elem == "long":
                lines.append("            printf(\"%lld\", r[_k]);")
            else:
                lines.append("            printf(\"%d\", r[_k]);")
            lines.append("        }")
            lines.append("        printf(\"]\\n\"); fflush(stdout);")
        elif return_type == "string":
            lines.append(f"        char* r = {call};")
            lines.append(f"        printf(\"{MARKER}{i}@@OK@@\");")
            lines.append("        atEscPrint(r);")
            lines.append("        printf(\"\\n\"); fflush(stdout);")
        elif return_type == "double":
            lines.append(f"        double r = {call};")
            lines.append("        char _b[64];")
            lines.append("        atFmtDouble(r, _b);")
            lines.append(f"        printf(\"{MARKER}{i}@@OK@@%s\\n\", _b); fflush(stdout);")
        elif return_type == "boolean":
            lines.append(f"        bool r = {call};")
            lines.append(f"        printf(\"{MARKER}{i}@@OK@@%s\\n\", r ? \"true\" : \"false\"); fflush(stdout);")
        elif return_type == "long":
            lines.append(f"        long long r = {call};")
            lines.append(f"        printf(\"{MARKER}{i}@@OK@@%lld\\n\", r); fflush(stdout);")
        else:
            lines.append(f"        int r = {call};")
            lines.append(f"        printf(\"{MARKER}{i}@@OK@@%d\\n\", r); fflush(stdout);")
        lines.append("    }")
    lines.append("    return 0;")
    lines.append("}")
    return "\n".join(lines) + "\n"


def build_driver(language, function_name, params, return_type, test_cases):
    if language == "Python":
        return _python_driver(function_name, params, return_type, test_cases)
    if language == "Java":
        return _java_driver(function_name, params, return_type, test_cases)
    if language == "C++":
        return _cpp_driver(function_name, params, return_type, test_cases)
    if language == "C":
        return _c_driver(function_name, params, return_type, test_cases)
    raise ValueError(f"Unsupported language: {language}")


_C_FIXED_INCLUDES = (
    "#include <stdio.h>\n"
    "#include <stdlib.h>\n"
    "#include <string.h>\n"
    "#include <stdbool.h>\n"
)


def assemble_source(language, user_code, driver_code):
    """Learner's code + hidden driver, in the single file the existing
    executor compiles/runs. For C, fixed includes go at the very top so
    they're available to both the learner's function and the driver
    appended after it (duplicate includes of the same standard headers are
    harmless - they're all include-guarded)."""
    if language == "C":
        return _C_FIXED_INCLUDES + "\n" + (user_code or "").rstrip() + "\n\n" + driver_code
    return (user_code or "").rstrip() + "\n\n" + driver_code
