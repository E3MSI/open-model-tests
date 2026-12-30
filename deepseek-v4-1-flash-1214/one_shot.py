"""One-shot coding test: DeepSeek V4.1 Flash 1214 (Entrim) vs Claude Opus 5.5 (Anthropic).

    python one_shot.py selfcheck        # every hidden test passes on the reference solutions
    python one_shot.py run --runs 2     # both models, every task, my-results/one-shot-<time>/
    python one_shot.py report my-results/one-shot-<time>
"""

import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import anthropic

from common import api_key
from tasks import TASKS

HERE = Path(__file__).resolve().parent
ENTRIM_URL = "https://api.entrim.ai/v1/chat/completions"
DEEPSEEK = "deepseek-ai/DeepSeek-V4.1-Flash-1214"
OPUS = "claude-opus-5-5"
# per 1M tokens: input, output
PRICES = {"deepseek-1214": (0.20, 0.60), "opus-5.5": (4.00, 20.00)}
MODELS = os.environ.get("ONLY", "deepseek-1214,opus-5.5").split(",")  # ONLY=deepseek-1214 skips Claude
OPUS_BUDGET = 30.0  # stop sending Opus requests past this spend

PROMPT = """Write a Python 3.12 module that implements the following. Standard library only.
Reply with the complete module in a single ```python code block and nothing else.

{spec}"""


def extract_code(text):
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text or "", re.S)
    return max(blocks, key=len) if blocks else (text or "")


def grade(code, tests):
    with tempfile.TemporaryDirectory() as d:
        Path(d, "solution.py").write_text(code)
        Path(d, "test_task.py").write_text(tests)
        try:
            p = subprocess.run([sys.executable, "-E", "-s", "-m", "unittest", "-v", "test_task"], cwd=d,
                               capture_output=True, text=True, timeout=60)
            out = p.stdout + p.stderr
            ok = p.returncode == 0
        except subprocess.TimeoutExpired:
            return False, "timeout"
    ran = re.search(r"Ran (\d+) test", out)
    return ok, (out[-1200:] if not ok else f"passed {ran.group(1) if ran else '?'} tests")


# ---------------- models ----------------


def call_deepseek(spec, key):
    body = json.dumps({"model": DEEPSEEK, "max_tokens": 32000, "reasoning_effort": "high",
                       "messages": [{"role": "user", "content": PROMPT.format(spec=spec)}]}).encode()
    for attempt in range(4):
        req = urllib.request.Request(ENTRIM_URL, data=body,
                                     headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
        start = time.time()
        try:
            with urllib.request.urlopen(req, timeout=900) as r:
                p = json.loads(r.read())
            u = p.get("usage") or {}
            return p["choices"][0]["message"].get("content") or "", {
                "input": u.get("prompt_tokens", 0), "output": u.get("completion_tokens", 0),
                "seconds": round(time.time() - start, 1), "stop": p["choices"][0].get("finish_reason")}
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as e:
            if attempt == 3:
                raise RuntimeError(str(e)) from None
            time.sleep(15 * (attempt + 1))


def call_opus(spec, client):
    start = time.time()
    with client.messages.stream(model=OPUS, max_tokens=32000, output_config={"effort": "high"},
                                messages=[{"role": "user", "content": PROMPT.format(spec=spec)}]) as stream:
        msg = stream.get_final_message()
    text = "".join(b.text for b in msg.content if b.type == "text")
    return text, {"input": msg.usage.input_tokens, "output": msg.usage.output_tokens,
                  "seconds": round(time.time() - start, 1), "stop": msg.stop_reason}


def cost(model, usage):
    pin, pout = PRICES[model]
    return (usage["input"] * pin + usage["output"] * pout) / 1e6


# ---------------- commands ----------------


def selfcheck():
    ok_all = True
    for t in TASKS:
        ok, detail = grade(t["reference"], t["tests"])
        print(f"{t['id']:16} {'OK ' if ok else 'FAIL'} {detail if ok else ''}")
        if not ok:
            ok_all = False
            print(detail)
    print("ALL OK" if ok_all else "TESTS BROKEN")
    return ok_all


def run(runs):
    out = HERE / "my-results" / time.strftime("one-shot-%Y%m%d-%H%M%S")
    out.mkdir(parents=True)
    entrim_key = api_key("ENTRIM_API_KEY")
    opus = anthropic.Anthropic(api_key=api_key("ANTHROPIC_API_KEY")) if "opus-5.5" in MODELS else None
    lock = threading.Lock()
    spent = {"opus-5.5": 0.0}

    def one(model, task, run_no):
        if model == "opus-5.5" and spent["opus-5.5"] > OPUS_BUDGET:
            rec = {"model": model, "task": task["id"], "run": run_no, "error": "skipped: budget"}
        else:
            try:
                text, usage = call_opus(task["spec"], opus) if model == "opus-5.5" else call_deepseek(task["spec"], entrim_key)
                passed, detail = grade(extract_code(text), task["tests"])
                rec = {"model": model, "task": task["id"], "run": run_no, "passed": passed, "detail": detail,
                       "usage": usage, "cost": cost(model, usage), "code": extract_code(text)}
            except Exception as e:  # recorded, the run continues
                rec = {"model": model, "task": task["id"], "run": run_no, "error": str(e)[:300]}
        with lock:
            if "cost" in rec and model == "opus-5.5":
                spent["opus-5.5"] += rec["cost"]
            with open(out / "results.jsonl", "a") as f:
                f.write(json.dumps(rec) + "\n")
        status = rec.get("error") or ("PASS" if rec["passed"] else "fail")
        print(f"[{model}] {task['id']} run {run_no}: {status}", flush=True)

    jobs = [(m, t, r) for r in range(runs) for t in TASKS for m in MODELS]
    with ThreadPoolExecutor(3) as ds_pool, ThreadPoolExecutor(4) as op_pool:
        futures = [(op_pool if m == "opus-5.5" else ds_pool).submit(one, m, t, r) for m, t, r in jobs]
        for f in futures:
            f.result()
    report(out)


def report(out):
    out = Path(out)
    rows = [json.loads(l) for l in (out / "results.jsonl").read_text().splitlines()]
    lines = ["| model | solved | errors | avg output tokens | avg seconds | total cost | cost per task |",
             "|---|---|---|---|---|---|---|"]
    for model in ("deepseek-1214", "opus-5.5"):
        r = [x for x in rows if x["model"] == model]
        done = [x for x in r if "passed" in x]
        if not done:
            continue
        solved = sum(x["passed"] for x in done)
        total = sum(x["cost"] for x in done)
        lines.append(f"| {model} | {solved}/{len(done)} | {len(r) - len(done)} | "
                     f"{sum(x['usage']['output'] for x in done) / len(done):,.0f} | "
                     f"{sum(x['usage']['seconds'] for x in done) / len(done):.0f} | ${total:.2f} | ${total / len(done):.4f} |")
    lines += ["", "| task | deepseek-1214 | opus-5.5 |", "|---|---|---|"]
    for t in TASKS:
        cells = []
        for model in ("deepseek-1214", "opus-5.5"):
            r = [x for x in rows if x["model"] == model and x["task"] == t["id"] and "passed" in x]
            cells.append(f"{sum(x['passed'] for x in r)}/{len(r)}" if r else "-")
        lines.append(f"| {t['id']} | {cells[0]} | {cells[1]} |")
    errs = [x for x in rows if "error" in x]
    if errs:
        lines += ["", "Errors:"] + [f"- {x['model']} {x['task']} run {x['run']}: {x['error']}" for x in errs]
    text = "\n".join(lines)
    (out / "report.md").write_text(text)
    print(text)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "selfcheck":
        sys.exit(0 if selfcheck() else 1)
    elif cmd == "run":
        run(int(sys.argv[sys.argv.index("--runs") + 1]) if "--runs" in sys.argv else 2)
    elif cmd == "report":
        report(sys.argv[2])
    else:
        print(__doc__)
