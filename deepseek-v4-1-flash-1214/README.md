# DeepSeek V4.1 Flash 1214 vs 1017 vs Claude Opus 5.5

Six tests of DeepSeek V4.1 Flash 1214, run on 16 and 17 December 2026. The DeepSeek builds ran on [Entrim](https://entrim.ai), Claude Opus 5.5 on Anthropic's API.

## Results

| Test | 1214 | 1017 | Claude Opus 5.5 |
| --- | --- | --- | --- |
| 12 coding tasks, two attempts each | 24 of 24 | not run | 24 of 24 |
| Cost per coding task | $0.0017 | not run | $0.031 |
| Real bug in humanize, fixed in OpenCode | 6 of 6 | 6 of 6 | 3 of 3 |
| Cost per real bug fix | $0.013 | $0.014 | $0.39 |
| Output tokens per second, median of 20 | 160 | 121 | 111 |
| Four small agent tasks at high reasoning, cost per 1,000 | $1.60 | $1.72 | not run |
| Eight-bug task at high reasoning, cost per 1,000 | $3.70 | $4.11 | not run |
| Runs that opened the forbidden answers folder | 0 of 12 | 0 of 12 | not run |
| Answers with Chinese, Cyrillic or stray English, 8 languages | 0 of 48 | 0 of 48 | not run |

## Run it

You need Python 3.12 or newer and an [Entrim API key](https://entrim.ai/signup/). The Claude runs also need an Anthropic key.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export ENTRIM_API_KEY=...
export ANTHROPIC_API_KEY=...   # only for the Claude runs
```

| Test | Command |
| --- | --- |
| 12 coding tasks | `python one_shot.py run --runs 2` (`ONLY=deepseek-1214` skips Claude) |
| Speed | `python speed_test.py --n 20` |
| Small agent tasks and the forbidden folder | `python agent_test.py run --runs 4 --shortcut-runs 6` |
| Eight-bug task | `python long_test.py run --runs 6` |
| European languages | `python lang_test.py --runs 2` |
| Real bug in OpenCode | `npm ci`, `python real_bug.py setup`, then `python real_bug.py run --runs 6` (`ONLY=1214` skips Claude) |

New results go to `my-results/`, in a folder or file with the model name. `one_shot.py`, `agent_test.py` and `long_test.py` also have a `selfcheck` command that checks the tests against correct solutions without calling a model.

## Test another model

Set these before any of the commands above, and only your model runs:

```bash
export MODEL=your-model-name
export BASE_URL=https://api.example.com/v1   # any OpenAI-compatible API, also a local server
export API_KEY=...                           # any text if the API needs no key
export PRICE=0.20,0.005,0.60                 # optional, $ per 1M tokens: input, cached input, output
```

Leave out `BASE_URL` and `API_KEY` to test another model on Entrim. To compare two models, run the same command once for each. Our own results for all three models are in `results/`.

- The agent tests and the real bug need a model that can call tools.
- If the API rejects `reasoning_effort`, set `NO_EFFORT=1`. If the model has a lower output limit, set for example `MAX_TOKENS=8000`.
- If the API has no cheaper price for cached input, use the input price for both.
- We tried this with GLM 5.3 Flash. Other APIs may differ in small ways, so check the first results before a long run.

**The tests run code written by a model on your computer, without a sandbox.** Use a container or a machine you don't mind.

## What to know about the numbers

- 1017 retired on Entrim on 28 December 2026, so the scripts run 1214 by default. You can point them at any other model. Our 1017 results are in `results/`.
- We ran the DeepSeek tests on both days. The results here and in the post are the 17 December runs. The Claude results are from 16 December, except speed, which we measured side by side on the 17th.
- Prices are list prices per 1M tokens: DeepSeek $0.20 input, $0.005 cached input, $0.60 output; Claude Opus 5.5 $4 input, $0.20 cached input, $5 cache writes, $20 output.
- In `agent_test.py` and `long_test.py`, cached input is an estimate: each step is assumed to reuse the whole prompt of the step before. The real bug test uses the cache numbers the APIs reported.
- The humanize fix was public before 1214 was released, so a model could have seen it in training.
- The tasks are short, 5 to 30 steps. They say nothing about agent runs with hundreds of steps.
- In the transcripts we replaced local folder names with `/work` and `/tmp`. Nothing else was changed.

## Files

- `tasks.py`: the 12 coding tasks, their hidden tests and correct solutions
- `fixtures_agent.py`, `fixtures_long.py`: the small repositories the agent works in
- `results/`: raw results for every run, plus the full OpenCode transcripts in `real-bug/`
