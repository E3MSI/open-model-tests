"""API keys come from the environment: ENTRIM_API_KEY and, for the Claude runs, ANTHROPIC_API_KEY."""

import os


def api_key(name):
    value = os.environ.get(name)
    if not value:
        raise SystemExit(f"Set {name} first, for example: export {name}=...")
    return value
