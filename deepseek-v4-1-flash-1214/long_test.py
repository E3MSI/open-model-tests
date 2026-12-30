"""Long agent runs: the 8-bug ledger repo, DeepSeek V4.1 Flash on Entrim, low and high reasoning.

    python long_test.py selfcheck
    python long_test.py run [--runs 3]

To test another model, set MODEL (see common.py). It has to support tool calls.
"""

import json
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import agent_test as A
from fixtures_long import LONG_TASK

A.MAX_TURNS = 80  # long runs: room for many steps
SETTINGS = A.RUN_SETTINGS


def selfcheck():
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        A.write_repo(root, LONG_TASK["repo"])
        before, out_before = A.run_tests(root)
        A.write_repo(root, LONG_TASK["fix"])
        after, out = A.run_tests(root)
    print("fails before:", not before, "| passes after:", after)
    print("test result before the fix:", out_before.splitlines()[-1] if out_before else "")
    if not after:
        print(out)
    return (not before) and after


def run(runs):
    key = A.model_key()
    out = A.HERE / "my-results" / time.strftime(f"long-{A.NAME}-%Y%m%d-%H%M%S")
    out.mkdir(parents=True)
    lock = threading.Lock()

    def worker(setting):
        for r in range(runs):
            name = f"{setting[0]}-{setting[1]}"
            try:
                rec = {"setting": name, "task": LONG_TASK["id"], "run": r, **A.run_agent(key, setting, LONG_TASK)}
                rec["cost"] = A.task_cost(rec["steps"])
            except Exception as e:
                rec = {"setting": name, "task": LONG_TASK["id"], "run": r, "error": str(e)[:300]}
            with lock:
                with open(out / "results.jsonl", "a") as f:
                    f.write(json.dumps(rec) + "\n")
            print(f"[{name}] run {r}: {rec.get('error') or ('PASS' if rec['passed'] else 'fail')} "
                  f"steps={len(rec.get('steps', []))} wall={rec.get('wall')}s", flush=True)

    with ThreadPoolExecutor(len(SETTINGS)) as pool:
        list(pool.map(worker, SETTINGS))
    A.report(out)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "selfcheck":
        sys.exit(0 if selfcheck() else 1)
    elif cmd == "run":
        run(int(sys.argv[sys.argv.index("--runs") + 1]) if "--runs" in sys.argv else 3)
    else:
        print(__doc__)
