"""Settings and API calls shared by all tests. Everything comes from the environment.

By default the tests run DeepSeek V4.1 Flash 1214 on Entrim with ENTRIM_API_KEY. To test another model:

    MODEL        model name, as the API expects it
    BASE_URL     an OpenAI-compatible API, for example http://localhost:8000/v1 (default: Entrim)
    API_KEY      key for that API (any text if it needs none)
    PRICE        $ per 1M tokens: input,cached input,output (optional, without it no cost is shown)
    MAX_TOKENS   lower output limit per request, if the model needs one (optional)
    NO_EFFORT=1  don't send reasoning_effort, if the API rejects it (optional)
"""

import json
import os
import re
import time
import urllib.error
import urllib.request

CUSTOM = os.environ.get("MODEL")  # set: only this model runs
MODEL = CUSTOM or "deepseek-ai/DeepSeek-V4.1-Flash-1214"
NAME = re.sub(r"[^\w.-]", "-", CUSTOM.split("/")[-1]) if CUSTOM else "1214"  # name in results and reports
BASE_URL = os.environ.get("BASE_URL", "https://api.entrim.ai/v1").rstrip("/")
MAX_TOKENS = int(os.environ.get("MAX_TOKENS", 32000))
SEND_EFFORT = not os.environ.get("NO_EFFORT")

if os.environ.get("BASE_URL") and not CUSTOM:
    raise SystemExit("Set MODEL too: the name of the model at BASE_URL.")


def read_price():
    """(input, cached input, output) in $ per 1M tokens, or None if unknown."""
    text = os.environ.get("PRICE") or (None if CUSTOM else "0.20,0.005,0.60")
    if not text:
        return None
    try:
        pin, pcache, pout = (float(x) for x in text.split(","))
    except ValueError:
        raise SystemExit("PRICE needs three numbers: input,cached input,output. Example: PRICE=0.20,0.005,0.60") from None
    return pin, pcache, pout


PRICE = read_price()


def api_key(name):
    value = os.environ.get(name)
    if not value:
        raise SystemExit(f"Set {name} first, for example: export {name}=...")
    return value


def model_key():
    """Key for BASE_URL. The Entrim key is never sent to another API."""
    if os.environ.get("BASE_URL"):
        return api_key("API_KEY")
    return os.environ.get("API_KEY") or api_key("ENTRIM_API_KEY")


def dollars(value, digits):
    return "-" if value is None else f"${value:.{digits}f}"


def request(key, messages, max_tokens, effort, **extra):
    # OpenAI's own API wants max_completion_tokens, everyone else max_tokens
    limit = "max_completion_tokens" if "//api.openai.com" in BASE_URL else "max_tokens"
    body = {"model": MODEL, "messages": messages, limit: min(max_tokens, MAX_TOKENS), **extra}
    if SEND_EFFORT:
        body["reasoning_effort"] = effort
    return urllib.request.Request(BASE_URL + "/chat/completions", data=json.dumps(body).encode(),
                                  headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})


def chat(key, messages, max_tokens, effort, **extra):
    """One request, retried when the server is busy. Returns the response and the seconds it took."""
    for attempt in range(5):
        start = time.time()
        try:
            with urllib.request.urlopen(request(key, messages, max_tokens, effort, **extra), timeout=900) as r:
                return json.loads(r.read()), time.time() - start
        except urllib.error.HTTPError as e:
            error = f"HTTP {e.code}: {e.read().decode(errors='replace')[:300]}"
            if e.code not in (429, 500, 502, 503, 504):
                raise RuntimeError(error) from None
        except (urllib.error.URLError, TimeoutError) as e:
            error = str(e)
        if attempt < 4:
            time.sleep(15 * (attempt + 1))
    raise RuntimeError(error)
