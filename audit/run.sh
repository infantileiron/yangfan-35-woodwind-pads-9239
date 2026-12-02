#!/usr/bin/env bash
# 端到端复算抽检审计；产物写入 ./output/
set -euo pipefail
cd "$(dirname "$0")"
python3 run_audit.py "$@"
