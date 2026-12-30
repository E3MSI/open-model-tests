"""Speed: DeepSeek V4.1 Flash on Entrim, Claude Opus 5.5 on Anthropic's API.

    python speed_test.py [--n 20]

20 streamed requests per model, one at a time, reasoning effort low on all of them (so thinking time
doesn't dominate). Per request: time to first streamed token, time to first answer token, total
time, output tokens, and output tokens per second after the first token.
"""

import json
import os
import statistics
import sys
import time
import urllib.request
from pathlib import Path

import anthropic

from common import api_key

HERE = Path(__file__).resolve().parent
URL = "https://api.entrim.ai/v1/chat/completions"
TOPICS = ["how a hash map handles collisions", "what a database index is", "how TLS keeps a connection private",
          "what a race condition is", "how garbage collection works", "what eventual consistency means",
          "how a CDN speeds up a website", "what idempotency means for an API", "how OAuth sign-in works",
          "what a vector database is", "how prompt caching lowers LLM costs", "what a message queue is for",
          "how DNS resolves a domain", "what a mixture-of-experts model is", "how rate limiting works",
          "what containers are", "how a B-tree stays balanced", "what a webhook is", "how gzip compresses text",
          "what backpressure is in streaming systems"]


def prompt(topic):
    return f"Explain {topic} to a developer in about 250 words. Plain text, no headings."


def entrim(model, key, topic):
    body = json.dumps({"model": model, "stream": True, "stream_options": {"include_usage": True},
                       "reasoning_effort": "low", "max_tokens": 4000,
                       "messages": [{"role": "user", "content": prompt(topic)}]}).encode()
    req = urllib.request.Request(URL, data=body, headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    t0 = time.time()
    first = first_answer = None
    usage = {}
    with urllib.request.urlopen(req, timeout=300) as r:
        for raw in r:
            line = raw.decode("utf-8", "ignore").strip()
            if not line.startswith("data:") or line == "data: [DONE]":
                continue
            chunk = json.loads(line[5:])
            if chunk.get("usage"):
                usage = chunk["usage"]
            for ch in chunk.get("choices") or []:
                d = ch.get("delta") or {}
                if (d.get("reasoning_content") or d.get("content")) and first is None:
                    first = time.time()
                if d.get("content") and first_answer is None:
                    first_answer = time.time()
    end = time.time()
    return t0, first, first_answer, end, usage.get("completion_tokens", 0)


def opus(client, topic):
    t0 = time.time()
    first = first_answer = None
    with client.messages.stream(model="claude-opus-5-5", max_tokens=4000, output_config={"effort": "low"},
                                messages=[{"role": "user", "content": prompt(topic)}]) as stream:
        for event in stream:
            if event.type == "content_block_delta":
                if first is None:
                    first = time.time()
                if event.delta.type == "text_delta" and first_answer is None:
                    first_answer = time.time()
        msg = stream.get_final_message()
    return t0, first, first_answer, time.time(), msg.usage.output_tokens


def main(n):
    key = api_key("ENTRIM_API_KEY")
    runners = {
        "deepseek-1214 (Entrim)": lambda t: entrim("deepseek-ai/DeepSeek-V4.1-Flash-1214", key, t),
    }
    if os.environ.get("ANTHROPIC_API_KEY"):  # without a key, only DeepSeek runs
        client = anthropic.Anthropic()
        runners["opus-5.5 (Anthropic)"] = lambda t: opus(client, t)
    out = HERE / "my-results" / time.strftime("speed-%Y%m%d-%H%M%S.jsonl")
    out.parent.mkdir(exist_ok=True)
    rows = {name: [] for name in runners}
    for i in range(n):  # interleave the models so time-of-day load hits all of them equally
        topic = TOPICS[i % len(TOPICS)]
        for name, fn in runners.items():
            try:
                t0, first, first_answer, end, tokens = fn(topic)
                rec = {"model": name, "topic": topic, "ttft": first - t0, "ttfa": first_answer - t0,
                       "total": end - t0, "tokens": tokens, "tps": tokens / max(end - first, 1e-6)}
            except Exception as e:
                rec = {"model": name, "topic": topic, "error": str(e)[:200]}
            rows[name].append(rec)
            with open(out, "a") as f:
                f.write(json.dumps(rec) + "\n")
            print(f"{name:24} {topic[:40]:40} " + (rec.get("error") or
                  f"ttft {rec['ttft']:.2f}s  answer {rec['ttfa']:.2f}s  {rec['tps']:.0f} tok/s"), flush=True)
    print("\n| model | requests | median time to first token | median time to first answer token | median tokens/s | median total |")
    print("|---|---|---|---|---|---|")
    for name, r in rows.items():
        ok = [x for x in r if "error" not in x]
        if ok:
            med = lambda k: statistics.median(x[k] for x in ok)
            print(f"| {name} | {len(ok)}/{len(r)} | {med('ttft'):.2f}s | {med('ttfa'):.2f}s | {med('tps'):.0f} | {med('total'):.1f}s |")


if __name__ == "__main__":
    main(int(sys.argv[sys.argv.index("--n") + 1]) if "--n" in sys.argv else 20)
