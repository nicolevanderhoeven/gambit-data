#!/bin/bash
# usage: run.sh <setting> <positions.jsonl> <out_dir> [runner.py options]
# Loads the provider keys from ENV_FILE (default: none) into this process only, maps the project keys to the names the
# SDKs read, and runs the sampler. Keys are never printed or written.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
PY=${PY:-python3}
if [ -n "${ENV_FILE:-}" ]; then set -a; . "$ENV_FILE"; set +a; fi
export ANTHROPIC_API_KEY=${OG_ANTHROPIC_API_KEY:-${ANTHROPIC_API_KEY:-}}
export OPENAI_API_KEY=${OG_OPENAI_API_KEY:-${OPENAI_API_KEY:-}}
export GEMINI_API_KEY=${OG_GEMINI_API_KEY:-${GEMINI_API_KEY:-}}
exec "$PY" "$HERE/runner.py" "$@"
