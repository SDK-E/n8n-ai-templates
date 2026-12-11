#!/usr/bin/env bash
# Downloads the n8n node packages (definitions only, no install) that validate.py checks against,
# once per supported n8n release line:
#   current      n8n 3.x (Docker and n8n Cloud): the latest node packages on npm
#   maintenance  n8n 2.x (the npm `n8n` package, security fixes until at least Dec 2027):
#                the node packages that the latest `n8n` npm release depends on
# Overrides: N8N_CURRENT_BASE_VERSION, N8N_CURRENT_LANGCHAIN_VERSION, N8N_MAINTENANCE_VERSION.
set -euo pipefail
cd "$(dirname "$0")/.."
rm -rf .n8n-nodes && mkdir -p .n8n-nodes

fetch() { # <line> <package> <version> <directory>
  local tgz dir=".n8n-nodes/$1/$4"
  mkdir -p "$dir"
  tgz=$(cd ".n8n-nodes/$1" && npm pack "$2@$3" --silent)
  tar xzf ".n8n-nodes/$1/$tgz" -C "$dir" --strip-components=1 && rm ".n8n-nodes/$1/$tgz"
  echo "$1: $2 $(node -p "require('./$dir/package.json').version")" | tee -a .n8n-nodes/versions.txt
}

fetch current n8n-nodes-base "${N8N_CURRENT_BASE_VERSION:-latest}" n8n-nodes-base
fetch current @n8n/n8n-nodes-langchain "${N8N_CURRENT_LANGCHAIN_VERSION:-latest}" n8n-nodes-langchain

n8n_v2="$(npm view "n8n@${N8N_MAINTENANCE_VERSION:-latest}" version)"
fetch maintenance n8n-nodes-base "$(npm view "n8n@$n8n_v2" dependencies.n8n-nodes-base)" n8n-nodes-base
fetch maintenance @n8n/n8n-nodes-langchain "$(npm view "n8n@$n8n_v2" 'dependencies[@n8n/n8n-nodes-langchain]')" n8n-nodes-langchain
