"""
LLM provider switch for the agents' judgment steps (macro review, CMA judge).

One function, `structured(...)`: send a system prompt + user content, get back
a dict that matches a JSON schema — or (None, reason) so the caller can fall
back to its Python-only result. The provider is a setting:

  "ollama"     local open-source model through Ollama (free, private, runs on
               this Mac). Default model qwen3.5:9b: the strongest model that
               fits 16 GB of memory with room for long prompts.
  "mlx"        the same kind of local model through Apple's MLX framework —
               usually faster than Ollama on Apple-silicon Macs. MLX cannot
               force the output format, so the schema is given in the prompt
               and the answer is validated (with one retry) like the others.
  "openrouter" hosted open-source models (OpenRouter). Default is a FREE
               120B model; much stronger judgment than what fits on a 16 GB Mac.
               Needs OPENROUTER_API_KEY (free account at openrouter.ai).
  "groq"       hosted open-source models on Groq's fast hardware (70B default,
               free tier with rate limits). Needs GROQ_API_KEY (console.groq.com).
  "anthropic"  Claude through the API (billed per call on a Console account,
               separate from a Claude subscription).

Hosted providers receive the prompt (public market data and our model
outputs only). Free models on OpenRouter may log prompts.

Both are asked for output constrained to the schema; the result is also
validated here, and one retry is made with the validation error if it fails.
"""

import json
import re
import time

import requests
from jsonschema import Draft202012Validator

DEFAULT_MODELS = {
    "ollama": "qwen3.5:9b",
    "mlx": "mlx-community/Qwen3.5-9B-MLX-4bit",
    "openrouter": "nvidia/nemotron-3-super-120b-a12b:free",   # paid, stronger: qwen/qwen3-235b-a22b-2507
    "groq": "llama-3.3-70b-versatile",
    "anthropic": "claude-opus-5-5",
}
# When the default OpenRouter model is unavailable (free models come and go, and their
# hosts fail), these free models are tried in order. Once one works it is used for the
# rest of the session, so every asset in a run is judged by the same model.
OPENROUTER_FALLBACKS = [
    "nvidia/nemotron-3-super-120b-a12b:free",
    "nvidia/nemotron-3.5-super-vl:free",
    "google/gemma-4-31b-it:free",
    "minimax/minimax-m3.1-flash:free",
]
_ACTIVE_MODEL = {}     # provider -> fallback model that last worked in this session
HOSTED_TIMEOUT = 600   # seconds; a stuck request on a busy free model ends with a clear message
HOSTED = {   # OpenAI-compatible chat-completions services
    "openrouter": {"url": "https://openrouter.ai/api/v1", "key_env": "OPENROUTER_API_KEY",
                   "signup": "https://openrouter.ai/keys"},
    "groq": {"url": "https://api.groq.com/openai/v1", "key_env": "GROQ_API_KEY",
             "signup": "https://console.groq.com/keys"},
}
BREVITY = ("Keep every text field short and specific: at most 60 words each. "
           "Do not repeat yourself.")
_MLX_CACHE = {}       # model name -> (model, tokenizer); loading takes ~10s, so keep it
OLLAMA_URL = "http://localhost:11434"
OLLAMA_MAX_CONTEXT = 32768      # tokens; bigger contexts need more memory


def structured(system, user, schema, provider="ollama", model=None,
               max_tokens=16000, think=False, timeout=1800):
    """Returns (dict, note) on success or (None, reason) on failure.

    think: Ollama only. Off by default: a 9B model with thinking on spent a
    whole 2,000-token budget reasoning about a one-line question (2 minutes, no
    answer); with it off the same question took 3 seconds and was correct.
    Claude always uses adaptive thinking."""
    if model is None and provider == "openrouter":
        return _with_fallbacks(system, user, schema, max_tokens, think, timeout)
    model = model or DEFAULT_MODELS[provider]
    call = {"ollama": _ollama, "mlx": _mlx, "anthropic": _anthropic,
            "openrouter": _hosted("openrouter"), "groq": _hosted("groq")}.get(provider)
    if call is None:
        return None, (f"unknown LLM provider '{provider}' "
                      f"(use 'ollama', 'mlx', 'openrouter', 'groq' or 'anthropic')")
    if provider in ("ollama", "mlx"):
        system = system + "\n\n" + BREVITY   # small local models tend to ramble

    data, note = call(system, user, schema, model, max_tokens, think, timeout)
    if data is None and "ran out of output tokens" in note:
        # "Thinking" models can spend the whole budget reasoning before they answer (the
        # Nov 2026 run: successful reviews used 4,000-5,500 tokens against a 6,000 limit).
        # Retry once with a larger budget instead of giving up.
        bigger = min(max(2 * max_tokens, 16000), 32000)
        print(f"{model} ran out of answer space; retrying once with {bigger} tokens...", flush=True)
        data, note = call(system, user, schema, model, bigger, think, timeout)
    if data is None:
        return None, note
    errors = _schema_errors(schema, data)
    if errors:
        retry_user = (user + "\n\nYour previous answer did not match the required format:\n- "
                      + "\n- ".join(errors[:10]) + "\nReturn a corrected answer.")
        data, note = call(system, retry_user, schema, model, max_tokens, think, timeout)
        if data is None:
            return None, note
        errors = _schema_errors(schema, data)
        if errors:
            return None, f"{model} returned output that does not match the schema: {errors[0]}"
    return data, note


# failures that mean "this model is unavailable", so another model may work
_UNAVAILABLE = ("could not serve", "returned no answer", "error 5", "timed out", "Provider returned error")


def _with_fallbacks(system, user, schema, max_tokens, think, timeout):
    """OpenRouter without an explicit model: the model that already worked this
    session, else the fallback list in order. Key, rate-limit and schema problems
    are returned straight away (another model would not fix them)."""
    import threading
    lock = _with_fallbacks.__dict__.setdefault("lock", threading.Lock())
    tried = []
    while True:
        with lock:
            model = _ACTIVE_MODEL.get("openrouter") or next(
                (m for m in OPENROUTER_FALLBACKS if m not in _with_fallbacks.__dict__.setdefault("dead", set())), None)
        if model is None or model in tried:
            return None, "every OpenRouter fallback model failed: " + "; ".join(tried)
        data, note = structured(system, user, schema, provider="openrouter", model=model,
                                max_tokens=max_tokens, think=think, timeout=timeout)
        if data is not None:
            with lock:
                if _ACTIVE_MODEL.get("openrouter") != model:
                    _ACTIVE_MODEL["openrouter"] = model
                    if model != OPENROUTER_FALLBACKS[0]:
                        print(f"Using fallback model {model} for the rest of this session.", flush=True)
            return data, note
        if not any(k in note for k in _UNAVAILABLE):
            return None, note
        tried.append(f"{model}: {note[:120]}")
        with lock:
            _with_fallbacks.dead.add(model)
            if _ACTIVE_MODEL.get("openrouter") == model:
                _ACTIVE_MODEL.pop("openrouter")
        print(f"{model} unavailable, trying the next free model...", flush=True)


def model_of(note):
    """The model named in a call note ('judged by <model> (...)'), or None."""
    m = re.search(r"judged by (\S+)", note or "")
    return m.group(1) if m else None


def structured_with_backup(system, user, schema, provider="openrouter", model=None,
                           max_tokens=16000, **kw):
    """One committee call on an assigned model, with the original setup as backup.

    Mixed-model committee (see review.COMMITTEE_MODELS): each role is assigned a model
    from a different family, because if every agent shares one base model their errors
    may be correlated (the paper's "LLM monoculture" risk, Ang, Azimbayev & Kim 2026,
    section 5). If the assigned model gives no usable answer, the call is repeated
    with the original single-model setup (provider default plus its fallback chain),
    so a failed model costs diversity, never the answer. model=None is exactly the
    original behaviour. Returns (dict, note); the note names the model that answered."""
    if model is None:
        return structured(system, user, schema, provider=provider, max_tokens=max_tokens, **kw)
    data, note = structured(system, user, schema, provider=provider, model=model,
                            max_tokens=max_tokens, **kw)
    if data is not None:
        return data, note
    print(f"{model} gave no usable answer ({note[:100]}); using the original "
          "single-model setup for this call.", flush=True)
    data, backup_note = structured(system, user, schema, provider=provider, model=None,
                                   max_tokens=max_tokens, **kw)
    return data, f"{backup_note} [backup used: assigned {model} failed: {note[:120]}]"


PROBE_SCHEMA = {"type": "object", "properties": {"answer": {"type": "integer"}},
                "required": ["answer"], "additionalProperties": False}


def probe(models, provider="openrouter", timeout=120):
    """Quick availability test: one tiny structured question per model.
    Returns {model: (ok, note)}. Used before a mixed-model committee run so a
    model that is down is swapped for the backup straight away, not after a
    long timeout on every call."""
    out = {}
    for m in dict.fromkeys(models):
        if m is None:
            continue
        data, note = structured("Answer with JSON only.", 'What is 2 + 3? Reply as {"answer": <integer>}.',
                                PROBE_SCHEMA, provider=provider, model=m, max_tokens=2000, timeout=timeout)
        ok = data is not None and data.get("answer") == 5
        out[m] = (ok, note if data is None else ("ok" if ok else f"wrong answer {data}"))
    return out


def _schema_errors(schema, data):
    v = Draft202012Validator(schema)
    return [f"{'/'.join(map(str, e.path)) or '(root)'}: {e.message}" for e in v.iter_errors(data)]


def _parse_json(text):
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    # keep only the outermost JSON object if the model added words around it
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        text = text[start:end + 1]
    return json.loads(text)


# ------------------------------------------------------------------ Ollama

def _ollama(system, user, schema, model, max_tokens, think, timeout):
    try:
        tags = requests.get(f"{OLLAMA_URL}/api/tags", timeout=5).json()
    except requests.RequestException:
        return None, "Ollama is not running (start the Ollama app, or run `ollama serve`)"
    names = {m["name"] for m in tags.get("models", [])}
    if model not in names:
        return None, f"Ollama model '{model}' is not downloaded (run `ollama pull {model}`)"

    # Rough token estimate (~3.5 characters per token) to size the context window.
    needed = int((len(system) + len(user)) / 3.5) + max_tokens
    num_ctx = min(OLLAMA_MAX_CONTEXT, max(8192, 1024 * (needed // 1024 + 1)))
    payload = {
        "model": model,
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": user}],
        "format": schema,          # constrained decoding to the JSON schema
        "stream": False,
        "think": think,            # reasoning mode (off by default, see structured())
        "options": {"temperature": 0, "seed": 42, "num_ctx": num_ctx,
                    "num_predict": max_tokens},
    }
    try:
        r = requests.post(f"{OLLAMA_URL}/api/chat", json=payload, timeout=timeout)
        if r.status_code == 400 and "think" in r.text:      # model without a thinking mode
            payload.pop("think")
            r = requests.post(f"{OLLAMA_URL}/api/chat", json=payload, timeout=timeout)
        r.raise_for_status()
    except requests.Timeout:
        return None, f"Ollama timed out after {timeout}s (try a smaller model or think=False)"
    except requests.RequestException as e:
        return None, f"Ollama error: {e}"

    out = r.json()
    if out.get("done_reason") == "length":
        return None, f"{model} ran out of output tokens (raise max_tokens)"
    try:
        data = _parse_json(out["message"]["content"])
    except (KeyError, json.JSONDecodeError) as e:
        return None, f"{model} did not return valid JSON ({e})"
    secs = out.get("total_duration", 0) / 1e9
    return data, f"judged by {model} (local, Ollama, {secs:.0f}s, context {num_ctx} tokens)"


# ------------------------------------------------------------------ MLX

def _mlx(system, user, schema, model, max_tokens, think, timeout):
    try:
        from mlx_lm import load, stream_generate
        from mlx_lm.sample_utils import make_sampler
    except ImportError:
        return None, "mlx-lm not installed (pip install mlx-lm; Apple-silicon Macs only)"
    if model not in _MLX_CACHE:
        try:
            _MLX_CACHE[model] = load(model)
        except Exception as e:      # missing download, no network, unsupported model
            return None, f"could not load MLX model '{model}' ({e})"
    mdl, tok = _MLX_CACHE[model]

    system_with_schema = (system + "\n\nRespond with ONLY one JSON object (no markdown, no "
                          "commentary) that matches this JSON schema:\n" + json.dumps(schema))
    messages = [{"role": "system", "content": system_with_schema},
                {"role": "user", "content": user}]
    try:
        prompt = tok.apply_chat_template(messages, add_generation_prompt=True, tokenize=False,
                                         enable_thinking=think)
    except TypeError:               # template without a thinking switch
        prompt = tok.apply_chat_template(messages, add_generation_prompt=True, tokenize=False)

    text, last = "", None
    for last in stream_generate(mdl, tok, prompt, max_tokens=max_tokens,
                                sampler=make_sampler(temp=0.0)):
        text += last.text
    if last is not None and last.finish_reason == "length":
        return None, f"{model} ran out of output tokens (raise max_tokens)"
    try:
        data = _parse_json(text)
    except json.JSONDecodeError as e:
        return None, f"{model} did not return valid JSON ({e})"
    stats = ""
    if last is not None:
        stats = (f", {last.prompt_tokens} prompt tokens at {last.prompt_tps:.0f}/s, "
                 f"{last.generation_tokens} output tokens at {last.generation_tps:.0f}/s, "
                 f"peak memory {last.peak_memory:.1f} GB")
    return data, f"judged by {model.split('/')[-1]} (local, MLX{stats})"


# ------------------------------------------------------------------ hosted open models

def _hosted(name):
    """Build the call function for an OpenAI-compatible hosted service."""
    cfg = HOSTED[name]

    def call(system, user, schema, model, max_tokens, think, timeout):
        import os
        key = (os.environ.get(cfg["key_env"]) or "").strip()
        if not key:
            return None, f"{cfg['key_env']} not set (create a key at {cfg['signup']})"
        # A real key is one short line of plain characters. Pasting extra text into the
        # key prompt otherwise fails deep inside the HTTP library with an encoding error.
        if not key.isascii() or any(ch.isspace() for ch in key) or len(key) > 200:
            return None, (f"{cfg['key_env']} does not look like an API key ({len(key)} characters"
                          f"{', contains non-ASCII text' if not key.isascii() else ''}). Restart the "
                          f"kernel and paste only the key itself.")
        system_with_schema = (system + "\n\nRespond with ONLY one JSON object that matches "
                              "this JSON schema:\n" + json.dumps(schema))
        body = {
            "model": model,
            "messages": [{"role": "system", "content": system_with_schema},
                         {"role": "user", "content": user}],
            "temperature": 0,
            "max_tokens": max_tokens,
            "response_format": {"type": "json_schema",
                                "json_schema": {"name": "output", "strict": True, "schema": schema}},
        }
        if name == "openrouter":
            # only route to providers that honour response_format
            body["provider"] = {"require_parameters": True}
        headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
        url = f"{cfg['url']}/chat/completions"
        timeout = min(timeout, HOSTED_TIMEOUT)
        print(f"Waiting for {model} on {name} (free models: usually 1-5 minutes, "
              f"gives up after {timeout // 60} min)...", flush=True)
        started = time.time()
        try:
            r = _post_with_retry(url, headers, body, timeout)
            text = r.text.lower()
            if (r.status_code in (400, 422) and ("response_format" in text or "json_schema" in text)) or \
               (r.status_code == 404 and "no endpoints" in text):
                # No provider for this model honours schema-constrained output (OpenRouter
                # answers 404 "No endpoints found ..." when require_parameters filters them
                # all out): fall back to plain JSON mode; the schema is still in the prompt
                # and the answer is still validated against it.
                body["response_format"] = {"type": "json_object"}
                body.pop("provider", None)
                r = _post_with_retry(url, headers, body, timeout)
                if r.status_code == 404 and "no endpoints" in r.text.lower():
                    body.pop("response_format", None)        # last resort: prompt-only JSON
                    r = _post_with_retry(url, headers, body, timeout)
        except requests.Timeout:
            return None, f"{name} timed out after {timeout}s"
        except requests.RequestException as e:
            return None, f"could not reach {name} ({e})"
        except Exception as e:      # never let a provider problem crash the notebook
            return None, f"{name} request failed ({type(e).__name__}: {e})"

        if r.status_code == 401:
            return None, f"{name} rejected the API key ({cfg['key_env']})"
        if r.status_code == 404 or (r.status_code == 400 and "model" in r.text.lower()
                                    and "not" in r.text.lower()):
            return None, (f"{name} could not serve '{model}' (HTTP {r.status_code}: {_error_text(r)}). "
                          f"{_model_listed(name, headers, model)}")
        if r.status_code == 429:
            return None, f"{name} rate limit reached — wait a minute and retry (free tiers are limited)"
        if r.status_code >= 400:
            return None, f"{name} error {r.status_code}: {r.text[:300]}"

        out = r.json()
        if not out.get("choices"):
            # Busy free models sometimes answer HTTP 200 with an error object instead
            err = out.get("error") or {}
            return None, (f"{name} returned no answer"
                          f"{': ' + str(err.get('message'))[:200] if err else ''}")
        choice = out["choices"][0]
        if choice.get("finish_reason") == "length":
            return None, f"{model} ran out of output tokens (raise max_tokens)"
        try:
            data = _parse_json(choice["message"]["content"] or "")
        except json.JSONDecodeError as e:
            return None, f"{model} did not return valid JSON ({e})"
        u = out.get("usage", {})
        secs = time.time() - started
        print(f"...answer received after {secs:.0f}s", flush=True)
        return data, (f"judged by {out.get('model', model)} (hosted, {name}, {secs:.0f}s, "
                      f"{u.get('prompt_tokens', '?')} in / {u.get('completion_tokens', '?')} out tokens)")
    return call


def _post_with_retry(url, headers, body, timeout, attempts=3, pause=15):
    """POST, retrying transient failures (rate limit, server error, or an HTTP 200
    reply that carries an error instead of an answer) after a short pause."""
    for i in range(attempts):
        r = requests.post(url, headers=headers, json=body, timeout=timeout)
        transient = r.status_code == 429 or r.status_code >= 500
        if r.status_code == 200:
            try:
                transient = not r.json().get("choices")
            except ValueError:
                transient = True
        if not transient or i == attempts - 1:
            return r
        time.sleep(pause * (i + 1))
    return r


def _error_text(r):
    """The provider's own error message, short."""
    try:
        err = r.json().get("error") or {}
        msg = err.get("message") or r.text
    except ValueError:
        msg = r.text
    return " ".join(str(msg).split())[:240]


def _model_listed(name, headers, model):
    """Say whether the model is in the provider's catalogue (it can be listed but
    unavailable to this account, e.g. because of OpenRouter privacy settings)."""
    try:
        ids = {m["id"] for m in requests.get(f"{HOSTED[name]['url']}/models", headers=headers,
                                             timeout=20).json().get("data", [])}
    except Exception:
        return "Could not check the model list."
    if model in ids:
        return ("The model is listed, so this is an availability or account-setting problem: "
                "check openrouter.ai/settings/privacy (free models need the matching data policy) "
                "or set LLM_MODEL to another free model.")
    return f"The model is not listed any more; pick another, e.g. {', '.join(sorted(i for i in ids if i.endswith(':free'))[:6])}."


def _available_models(name, headers):
    try:
        ids = [m["id"] for m in requests.get(f"{HOSTED[name]['url']}/models", headers=headers,
                                             timeout=20).json().get("data", [])]
        return "available include " + ", ".join(sorted(ids)[:25])
    except Exception:
        return "could not list available models"


# ------------------------------------------------------------------ Anthropic

def _anthropic(system, user, schema, model, max_tokens, think, timeout):
    try:
        import anthropic
    except ImportError:
        return None, "anthropic package not installed (pip install anthropic)"
    try:
        client = anthropic.Anthropic()
        response = client.beta.messages.create(
            model=model,
            max_tokens=max_tokens,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",                 # re-run on a fallback model if declined
            thinking={"type": "adaptive"},
            output_config={"effort": "high",
                           "format": {"type": "json_schema", "schema": schema}},
            system=system,
            messages=[{"role": "user", "content": user}],
        )
    except anthropic.AuthenticationError:
        return None, "no valid Anthropic credentials (set ANTHROPIC_API_KEY)"
    except anthropic.RateLimitError:
        return None, "rate limited by the Anthropic API — try again later"
    except anthropic.APIStatusError as e:
        return None, f"Anthropic API error {e.status_code}: {e.message}"
    except anthropic.APIConnectionError:
        return None, "could not reach the Anthropic API (network)"

    if response.stop_reason in ("refusal", "max_tokens"):
        return None, f"stopped early ({response.stop_reason})"
    text = next((b.text for b in response.content if b.type == "text"), None)
    if text is None:
        return None, "no text in the response"
    return json.loads(text), f"judged by {response.model} (Anthropic API)"
