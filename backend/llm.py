"""
Local LLM access via Ollama's HTTP API (fully offline, no external calls).
Default model = qwen2.5-coder:1.5b (fast, code-aware). Falls back to
tinyllama if the coder model isn't available.
"""
import json
import re
import time
import httpx

OLLAMA_URL = "http://localhost:11434/api/generate"  
DEFAULT_MODEL = "qwen2.5-coder:1.5b"
FALLBACK_MODEL = "tinyllama:latest"

TIMEOUT = httpx.Timeout(300.0, connect=10.0)


def _log_timing(model: str, wall_seconds: float, data: dict) -> None:
    """Ollama's response already breaks down where the time went - print it
    so timing variance is diagnosable instead of a mystery. load_duration
    being large/nonzero is the single biggest signal: it means the model
    had to load into memory for this call (cold start), which is the most
    common cause of a request suddenly taking way longer than usual.
    """
    ns = 1_000_000_000
    load_s = data.get("load_duration", 0) / ns
    prompt_eval_s = data.get("prompt_eval_duration", 0) / ns
    eval_s = data.get("eval_duration", 0) / ns
    eval_count = data.get("eval_count", 0)
    tok_per_s = (eval_count / eval_s) if eval_s > 0 else 0
    cold = " ⚠️  COLD LOAD" if load_s > 0.5 else ""
    print(
        f"[llm] model={model} wall={wall_seconds:.1f}s "
        f"load={load_s:.1f}s prompt_eval={prompt_eval_s:.1f}s "
        f"generate={eval_s:.1f}s ({eval_count} tok, {tok_per_s:.0f} tok/s){cold}"
    )


async def _call_ollama(prompt: str, model: str, system: str = "", temperature: float = 0.4, seed: int = None,
                        num_predict: int = 900) -> str:
    options = {"temperature": temperature, "num_predict": num_predict}
    if seed is not None:
        options["seed"] = seed
    payload = {
        "model": model,
        "prompt": prompt,
        "system": system,
        "stream": False,
        "options": options,
        # Keep the model resident in memory between requests instead of
        # unloading after Ollama's 5-minute default - avoids a slow cold
        # reload on every subsequent call, which is what a 120s timeout was
        # most likely tripping over.
        "keep_alive": "30m",
    }
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        try:
            start = time.perf_counter()
            resp = await client.post(OLLAMA_URL, json=payload)
            resp.raise_for_status()
            data = resp.json()
            _log_timing(model, time.perf_counter() - start, data)
            return data.get("response", "")
        except httpx.HTTPStatusError:
            if model != FALLBACK_MODEL:
                return await _call_ollama(prompt, FALLBACK_MODEL, system, temperature, seed)
            raise
        except httpx.ConnectError as e:
            raise RuntimeError(
                "Could not reach Ollama at localhost:11434. "
                "Make sure Ollama is running (`ollama serve`)."
            ) from e
        except httpx.TimeoutException as e:
            raise RuntimeError(
                f"Ollama took longer than {TIMEOUT.read}s to respond for model '{model}'. "
                "This usually means the model is cold-loading or your hardware is slow for this "
                "prompt length - try running `ollama run " + model + "` once manually to warm it up, "
                "or reduce num_predict."
            ) from e


def _sanitize_control_chars(text: str) -> str:
    """Small local models frequently emit raw, unescaped newlines/tabs inside
    JSON string values (very common when the string contains code). A raw
    control character inside a JSON string is invalid and breaks json.loads.
    This walks the text tracking string/escape state and escapes them."""
    out = []
    in_string = False
    escape = False
    for ch in text:
        if in_string:
            if escape:
                out.append(ch)
                escape = False
                continue
            if ch == "\\":
                out.append(ch)
                escape = True
                continue
            if ch == '"':
                in_string = False
                out.append(ch)
                continue
            if ch == "\n":
                out.append("\\n")
                continue
            if ch == "\r":
                continue
            if ch == "\t":
                out.append("\\t")
                continue
            out.append(ch)
        else:
            if ch == '"':
                in_string = True
            out.append(ch)
    return "".join(out)


def _fix_missing_commas(text: str) -> str:
    """Small local models frequently drop the comma between adjacent fields,
    e.g.:
        "line_number": 3
        "issue": "off by one"
    This only runs AFTER _sanitize_control_chars has already escaped real
    newlines inside string values, so any literal newline still in `text` at
    this point is structural whitespace between JSON tokens - not string
    content. That makes it safe to insert a comma wherever a value (ending in
    a quote, digit, `}`, `]`, or true/false/null) is immediately followed by
    whitespace and then the start of the next token - UNLESS the character
    right before that whitespace is one that's already valid there (`,` `{`
    `[` `:`), which would mean a comma is already present, or an object/array
    is opening, or a key's colon precedes its value.
    """
    return re.sub(r'([^\s,{\[:])(\s+)(["{\[])', r'\1,\2\3', text)


def _extract_json(text: str):
    """Pull the first valid JSON object/array out of a model response."""
    text = text.strip()
    text = re.sub(r"^```(json)?", "", text.strip())
    text = re.sub(r"```$", "", text.strip())
    match = re.search(r"(\{.*\}|\[.*\])", text, re.DOTALL)
    if not match:
        raise ValueError(f"No JSON found in LLM response: {text[:300]}")
    candidate = match.group(1)
    no_trailing_commas = re.sub(r",\s*([\]}])", r"\1", candidate)
    sanitized = _sanitize_control_chars(candidate)
    sanitized_no_trailing = _sanitize_control_chars(no_trailing_commas)
    attempts = [
        candidate,
        no_trailing_commas,  # trailing commas
        sanitized,  # raw newlines/tabs in strings
        sanitized_no_trailing,  # both
        _fix_missing_commas(sanitized_no_trailing),  # + missing commas between fields
    ]
    last_err = None
    for attempt in attempts:
        try:
            parsed = json.loads(attempt)
        except json.JSONDecodeError as e:
            last_err = e
            continue
        # Every prompt in this codebase asks for a JSON *object*. Small
        # models occasionally wrap that single object in a list anyway
        # (`[{...}]` instead of `{...}}`) - unwrap that automatically rather
        # than letting a caller crash with "list indices must be integers".
        # Anything else that isn't a plain object is genuinely malformed for
        # our purposes, so treat it like a parse failure and let the retry
        # loop in generate_json/generate_json_with_code have another go.
        if isinstance(parsed, list) and len(parsed) == 1 and isinstance(parsed[0], dict):
            parsed = parsed[0]
        if not isinstance(parsed, dict):
            last_err = ValueError(f"Expected a JSON object, got {type(parsed).__name__}: {attempt[:200]}")
            continue
        return parsed
    raise last_err


async def generate_json(prompt: str, system: str = "", model: str = DEFAULT_MODEL, retries: int = 1,
                         temperature: float = 0.4, seed: int = None):
    """Call the LLM and parse strict JSON out of its response, retrying on failure."""
    last_err = None
    for i in range(retries + 1):
        if i > 0:
            print(f"[llm] retry {i}/{retries} after JSON parse failure: {last_err}")
        # nudge the seed on each retry so a retry can't just repeat the same failure
        attempt_seed = (seed + i) if seed is not None else None
        raw = await _call_ollama(prompt, model, system, temperature, attempt_seed)
        try:
            return _extract_json(raw)
        except (ValueError, json.JSONDecodeError) as e:
            last_err = e
            continue
    raise RuntimeError(f"LLM did not return valid JSON after retries: {last_err}")


CODE_BLOCK_START = "===STARTER_CODE_START==="
CODE_BLOCK_END = "===STARTER_CODE_END==="

_CODE_BLOCK_RE = re.compile(
    re.escape(CODE_BLOCK_START) + r"\s*\n?(.*?)\n?" + re.escape(CODE_BLOCK_END),
    re.DOTALL,
)


def _extract_code_block(text: str):
    """Pull the verbatim text between CODE_BLOCK_START/END out of a model
    response, returning (code_or_None, remaining_text_with_that_span_removed).
    """
    match = _CODE_BLOCK_RE.search(text)
    if not match:
        return None, text
    code = match.group(1)
    remaining = text[: match.start()] + text[match.end():]
    return code, remaining


async def generate_json_with_code(prompt: str, system: str = "", model: str = DEFAULT_MODEL, retries: int = 1,
                                   temperature: float = 0.4, seed: int = None):
    """Like generate_json, but for prompts that ALSO ask the model to emit a
    verbatim source-code block wrapped in CODE_BLOCK_START/END markers.

    Small local models are unreliable at properly escaping quotes when asked
    to put source code inside a JSON string value - an unescaped `"` breaks
    json.loads in a way _sanitize_control_chars can't safely fix (a quote
    could legitimately end the string, or be code content; there's no way to
    tell without a real parser). Pulling the code out as a plain substring
    match BEFORE json-parsing whatever's left sidesteps that failure mode
    entirely, since plain text extraction needs no escaping at all.

    Returns (json_dict, code_str) - code_str is "" if the model didn't
    include a recognizable code block, so the caller can fall back to a
    static template.
    """
    last_err = None
    for i in range(retries + 1):
        if i > 0:
            print(f"[llm] retry {i}/{retries} after JSON parse failure: {last_err}")
        attempt_seed = (seed + i) if seed is not None else None
        raw = await _call_ollama(prompt, model, system, temperature, attempt_seed)
        code, remaining = _extract_code_block(raw)
        try:
            data = _extract_json(remaining)
            return data, (code or "").strip()
        except (ValueError, json.JSONDecodeError) as e:
            last_err = e
            continue
    raise RuntimeError(f"LLM did not return valid JSON after retries: {last_err}")


async def generate_text(prompt: str, system: str = "", model: str = DEFAULT_MODEL, temperature: float = 0.4) -> str:
    return (await _call_ollama(prompt, model, system, temperature)).strip()
