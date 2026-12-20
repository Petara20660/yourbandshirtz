#!/bin/bash
set -euo pipefail
RESOURCES="$(cd "$(dirname "$0")/../Resources" && pwd)"
export PYTHONPATH="$RESOURCES${PYTHONPATH:+:$PYTHONPATH}"
export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1
export DIFFUSERS_OFFLINE=1
export PYTHONUNBUFFERED=1
exec "__OFFLINE_AI_PYTHON__" -m offline_ai.desktop
