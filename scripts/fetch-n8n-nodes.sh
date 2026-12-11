#!/usr/bin/env bash
# Downloads the n8n node packages (definitions only, no install) that validate.py checks against.
# Uses the node packages that ship with the latest released n8n app (n8n-nodes-base can be
# published ahead of the app, and templates must import into the n8n people actually run).
# Set N8N_VERSION to test another n8n release, or N8N_NODES_BASE_VERSION /
# N8N_NODES_LANGCHAIN_VERSION to pin a node package directly.
set -euo pipefail
cd "$(dirname "$0")/.."
n8n_version="${N8N_VERSION:-latest}"
base_version="${N8N_NODES_BASE_VERSION:-$(npm view "n8n@$n8n_version" dependencies.n8n-nodes-base)}"
langchain_version="${N8N_NODES_LANGCHAIN_VERSION:-$(npm view "n8n@$n8n_version" 'dependencies[@n8n/n8n-nodes-langchain]')}"
rm -rf .n8n-nodes && mkdir -p .n8n-nodes && cd .n8n-nodes
echo "n8n $(npm view "n8n@$n8n_version" version)" | tee versions.txt
fetch() { # <package> <version> <directory>
  local tgz
  tgz=$(npm pack "$1@$2" --silent)
  mkdir "$3" && tar xzf "$tgz" -C "$3" --strip-components=1 && rm "$tgz"
  echo "$1 $(node -p "require('./$3/package.json').version")" | tee -a versions.txt
}
fetch n8n-nodes-base "$base_version" n8n-nodes-base
fetch @n8n/n8n-nodes-langchain "$langchain_version" n8n-nodes-langchain
