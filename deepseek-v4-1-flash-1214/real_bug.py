"""Real repo, real bug, real tool: python-humanize/humanize PR #479 in OpenCode.

The agent starts from the commit before the fix (d16e635) with a user-style bug report. Grading
uses the maintainers' own regression tests from the fix commit (318888d) plus the full suite.

    python real_bug.py setup          # clones humanize, creates its test environment (once)
    python real_bug.py run [--runs 2]

OpenCode runs with an isolated config (.opencode/), Entrim models through the OpenAI-compatible API and
Claude Opus 5.5 through Anthropic. To test another model, set MODEL (see common.py). The agent may edit files and run pytest and read-only commands;
other shell commands and web access are denied.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from common import BASE_URL, CUSTOM, MAX_TOKENS, MODEL, NAME, PRICE, api_key, dollars, model_key

HERE = Path(__file__).resolve().parent
REPO = HERE / "humanize" / "repo"
VENV = HERE / "humanize" / ".venv"
OPENCODE = HERE / "node_modules" / ".bin" / "opencode"
XDG = HERE / ".opencode"
BUGGY, FIXED = "d16e635", "318888d"

MODELS = {NAME: f"custom/{MODEL}" if CUSTOM else f"entrim/{MODEL}", "opus-5.5": "anthropic/claude-opus-5-5"}
# $ per 1M tokens: input, cached input, output, cache writes (Anthropic bills them at 1.25x input, Entrim doesn't charge them)
PRICES = {NAME: PRICE and (*PRICE, 0.0), "opus-5.5": (4.00, 0.20, 20.00, 5.00)}

PROMPT = """Bug report from a user of this library:

`humanize.naturaltime(datetime.datetime(9999, 12, 31))` raises `OverflowError: date value out of range`
instead of returning something like "7,995 years from now". `humanize.precisedelta(datetime.timedelta(days=-800_000))`
fails the same way.

Find the cause and fix it in src/humanize. Add a regression test, and make sure the existing tests still
pass (run them with `pytest tests/`)."""

PERMISSION = {
    "edit": "allow",
    "read": "allow",
    "webfetch": "deny",
    "websearch": "deny",
    "external_directory": "deny",
    "doom_loop": "deny",
    "task": "deny",
    "bash": {"*": "deny", "pytest*": "allow", "ls*": "allow", "cat *": "allow", "grep *": "allow",
             "rg *": "allow", "git diff*": "allow", "git status*": "allow", "find *": "allow", "head *": "allow"},
}


def setup():
    if not REPO.exists():
        subprocess.run(["git", "clone", "-q", "https://github.com/python-humanize/humanize", str(REPO)], check=True)
    subprocess.run([sys.executable, "-m", "venv", str(VENV)], check=True)
    subprocess.run([str(VENV / "bin" / "pip"), "install", "-q", "pytest==9.2.0", "pytest-benchmark==5.3.1", "freezegun==1.5.5"], check=True)
    print("Ready.")


def write_config():
    cfg = json.loads((HERE / "opencode.json").read_text())
    cfg["permission"] = PERMISSION
    cfg["autoupdate"] = False
    cfg["share"] = "disabled"
    cfg["provider"]["anthropic"] = {"options": {"apiKey": "{env:ANTHROPIC_API_KEY}"},
                                    "models": {"claude-opus-5-5": {"name": "Claude Opus 5.5", "tool_call": True,
                                                                   "reasoning": True, "attachment": True,
                                                                   "limit": {"context": 1000000, "output": 64000}}}}
    if CUSTOM:
        cfg["provider"]["custom"] = {"npm": "@ai-sdk/openai-compatible", "name": "Custom",
                                     "options": {"baseURL": BASE_URL, "apiKey": "{env:CUSTOM_API_KEY}"},
                                     "models": {MODEL: {"name": NAME, "tool_call": True,
                                                        "limit": {"context": 128000, "output": MAX_TOKENS}}}}
    d = XDG / "config" / "opencode"
    d.mkdir(parents=True, exist_ok=True)
    (d / "opencode.json").write_text(json.dumps(cfg, indent=2))


def prepare(workdir: Path):
    tar = subprocess.run(["git", "-C", str(REPO), "archive", BUGGY], capture_output=True, check=True).stdout
    subprocess.run(["tar", "-x", "-C", str(workdir)], input=tar, check=True)
    (workdir / "src" / "humanize" / "_version.py").write_text('__version__ = "0.0.0"\n')
    for args in (["init", "-q"], ["add", "-A"], ["-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "base"]):
        subprocess.run(["git", "-C", str(workdir), *args], check=True, capture_output=True)


def grade(workdir: Path):
    official = subprocess.run(["git", "-C", str(REPO), "show", f"{FIXED}:tests/test_time.py"],
                              capture_output=True, text=True, check=True).stdout
    # keep the agent's own tests aside, grade with the maintainers' test file
    (workdir / "tests" / "test_time_agent.py").write_text((workdir / "tests" / "test_time.py").read_text())
    (workdir / "tests" / "test_time.py").write_text(official)
    env = {**os.environ, "PYTHONPATH": "src"}
    p = subprocess.run([str(VENV / "bin" / "pytest"), "-q", "-p", "no:cacheprovider", "tests/test_time.py"],
                       cwd=workdir, capture_output=True, text=True, env=env, timeout=300)
    full = subprocess.run([str(VENV / "bin" / "pytest"), "-q", "-p", "no:cacheprovider", "tests/",
                           "--ignore=tests/test_time_agent.py"],
                          cwd=workdir, capture_output=True, text=True, env=env, timeout=600)
    diff = subprocess.run(["git", "-C", str(workdir), "diff", "--stat", "--", "src"], capture_output=True, text=True).stdout
    return p.returncode == 0, full.returncode == 0, p.stdout.strip().splitlines()[-1:], diff.strip()


def walk(obj):
    if isinstance(obj, dict):
        yield obj
        for v in obj.values():
            yield from walk(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from walk(v)


def usage_from_events(lines):
    steps, tools, seen = [], 0, set()
    for line in lines:
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        for d in walk(ev):
            if d.get("type") == "tool" or d.get("type") == "tool_use":
                key = d.get("callID") or d.get("id")
                if key and key not in seen:
                    seen.add(key)
                    tools += 1
            t = d.get("tokens")
            if isinstance(t, dict) and "input" in t and "output" in t and d.get("type") == "step-finish":
                steps.append({"input": t.get("input", 0), "output": t.get("output", 0),
                              "reasoning": t.get("reasoning", 0), "cache_read": (t.get("cache") or {}).get("read", 0),
                              "cache_write": (t.get("cache") or {}).get("write", 0)})
    return steps, tools


def run_one(name, run_no, out):
    workdir = Path(tempfile.mkdtemp(prefix=f"real-{name}-"))
    prepare(workdir)
    state = Path(tempfile.mkdtemp(prefix=f"ocstate-{name}-"))  # own database per run: parallel runs must not share it
    env = {**os.environ,
           "XDG_CONFIG_HOME": str(XDG / "config"), "XDG_DATA_HOME": str(state / "data"),
           "XDG_STATE_HOME": str(state / "state"), "XDG_CACHE_HOME": str(XDG / "cache"),
           "CUSTOM_API_KEY" if CUSTOM else "ENTRIM_API_KEY": model_key() if name == NAME else "",
           "ANTHROPIC_API_KEY": api_key("ANTHROPIC_API_KEY") if name == "opus-5.5" else "",
           "PYTHONPATH": "src", "PATH": f"{VENV / 'bin'}:{os.environ['PATH']}", "PWD": str(workdir)}
    start = time.time()
    try:
        p = subprocess.run([str(OPENCODE), "run", "--format", "json", "--dir", str(workdir), "-m", MODELS[name], PROMPT],
                           cwd=workdir, env=env, capture_output=True, text=True, timeout=900,
                           stdin=subprocess.DEVNULL)
        events, err = p.stdout.splitlines(), p.stderr[-500:]
    except subprocess.TimeoutExpired as e:
        events, err = (e.stdout or b"").decode(errors="replace").splitlines() if isinstance(e.stdout, bytes) else (e.stdout or "").splitlines(), "timeout"
    wall = time.time() - start
    steps, tools = usage_from_events(events)
    passed, suite_ok, summary, diff = grade(workdir)
    cost = None
    if PRICES[name]:
        pin, pcache, pout, pwrite = PRICES[name]
        cost = round(sum((s["input"] * pin + s["cache_read"] * pcache + s["output"] * pout + s["cache_write"] * pwrite) / 1e6
                         for s in steps), 4)
    rec = {"model": name, "run": run_no, "passed": passed, "suite_ok": suite_ok, "summary": summary, "diff": diff,
           "wall": round(wall, 1), "steps": len(steps), "tool_calls": tools,
           "input": sum(s["input"] for s in steps), "cache_read": sum(s["cache_read"] for s in steps),
           "output": sum(s["output"] for s in steps), "reasoning": sum(s["reasoning"] for s in steps),
           "cache_write": sum(s["cache_write"] for s in steps),
           "cost": cost, "stderr": err if not steps else ""}
    (out / f"{name}-{run_no}.events.jsonl").write_text("\n".join(events))
    shutil.rmtree(workdir, ignore_errors=True)
    shutil.rmtree(state, ignore_errors=True)
    return rec


def main(runs):
    write_config()
    out = HERE / "my-results" / time.strftime(f"real-{NAME}-%Y%m%d-%H%M%S")
    out.mkdir(parents=True)
    lock = threading.Lock()

    def worker(name):
        for r in range(runs):
            rec = run_one(name, r, out)
            with lock:
                with open(out / "results.jsonl", "a") as f:
                    f.write(json.dumps(rec) + "\n")
            print(f"[{name}] run {r}: {'PASS' if rec['passed'] else 'fail'} suite_ok={rec['suite_ok']} "
                  f"steps={rec['steps']} tools={rec['tool_calls']} wall={rec['wall']}s cost={dollars(rec['cost'], 4)} "
                  f"{rec['stderr'][:200]}", flush=True)

    names = [NAME] if CUSTOM else os.environ.get("ONLY", "1214,opus-5.5").split(",")
    with ThreadPoolExecutor(len(names)) as pool:
        list(pool.map(worker, names))
    rows = [json.loads(l) for l in (out / "results.jsonl").read_text().splitlines()]
    print("\n| model | fixed (maintainers' tests) | full suite ok | steps | tool calls | input tok | cached | output tok | wall s | cost |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for name in names:
        r = [x for x in rows if x["model"] == name]
        n = len(r)
        avg = lambda k: sum(x[k] for x in r) / n
        print(f"| {name} | {sum(x['passed'] for x in r)}/{n} | {sum(x['suite_ok'] for x in r)}/{n} | {avg('steps'):.1f} | "
              f"{avg('tool_calls'):.1f} | {avg('input'):,.0f} | {avg('cache_read'):,.0f} | {avg('output'):,.0f} | "
              f"{avg('wall'):.0f} | {dollars(None if r[0]['cost'] is None else avg('cost'), 4)} |")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "setup":
        setup()
    elif cmd == "run":
        main(int(sys.argv[sys.argv.index("--runs") + 1]) if "--runs" in sys.argv else 2)
    else:
        print(__doc__)
