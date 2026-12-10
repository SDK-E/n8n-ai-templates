#!/usr/bin/env bash
# Downloads the n8n node packages (definitions only, no install) that validate.py checks against.
# Uses the latest published versions; set N8N_NODES_BASE_VERSION / N8N_NODES_LANGCHAIN_VERSION to test another one.
set -euo pipefail
cd "$(dirname "$0")/.."
rm -rf .n8n-nodes && mkdir -p .n8n-nodes && cd .n8n-nodes
fetch() { # <package> <version> <directory>
  local tgz
  tgz=$(npm pack "$1@$2" --silent)
  mkdir "$3" && tar xzf "$tgz" -C "$3" --strip-components=1 && rm "$tgz"
  echo "$1 $(node -p "require('./$3/package.json').version")" | tee -a versions.txt
}
fetch n8n-nodes-base "${N8N_NODES_BASE_VERSION:-latest}" n8n-nodes-base
fetch @n8n/n8n-nodes-langchain "${N8N_NODES_LANGCHAIN_VERSION:-latest}" n8n-nodes-langchain
