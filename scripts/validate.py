"""Check every workflow against the n8n node definitions.

Checks node types, versions, parameter and option names, allowed values,
connections, and that every node is wired in. Run scripts/fetch-n8n-nodes.sh first.
"""

import json
import os
import re
import sys
from pathlib import Path

from jsonschema import Draft202012Validator, SchemaError

ROOT = Path(__file__).resolve().parent.parent


def read(path: Path | str) -> str:
    with open(path, encoding="utf-8") as f:
        return f.read()


# Paths to the node sources fetched by scripts/fetch-n8n-nodes.sh (override with env vars).
BASE = Path(os.environ.get("N8N_BASE_NODES", ROOT / ".n8n-nodes/n8n-nodes-base/dist/nodes"))
LC = Path(os.environ.get("N8N_LC_NODES", ROOT / ".n8n-nodes/n8n-nodes-langchain/dist/nodes"))

DIRS = {
    "n8n-nodes-base.emailReadImap": BASE / "EmailReadImap",
    "n8n-nodes-base.set": BASE / "Set",
    "n8n-nodes-base.code": BASE / "Code",
    "n8n-nodes-base.if": BASE / "If",
    "n8n-nodes-base.emailSend": BASE / "EmailSend",
    "n8n-nodes-base.extractFromFile": BASE / "Files/ExtractFromFile",
    "n8n-nodes-base.webhook": BASE / "Webhook",
    "n8n-nodes-base.httpRequest": BASE / "HttpRequest",
    "n8n-nodes-base.respondToWebhook": BASE / "RespondToWebhook",
    "n8n-nodes-base.scheduleTrigger": BASE / "Schedule",
    "n8n-nodes-base.rssFeedRead": BASE / "RssFeedRead",
    "n8n-nodes-base.stickyNote": BASE / "StickyNote",
    "@n8n/n8n-nodes-langchain.chainLlm": LC / "chains/ChainLLM",
    "@n8n/n8n-nodes-langchain.lmChatAnthropic": LC / "llms/LMChatAnthropic",
    "@n8n/n8n-nodes-langchain.outputParserStructured": LC / "output_parser/OutputParserStructured",
}
# Shared description files some nodes import their fields from.
EXTRA_SOURCES = {
    "@n8n": LC.parent / "utils/descriptions.js",
    "n8n-nodes-base.emailSend": BASE.parent / "utils/descriptions.js",
}
# Parameters whose value must be one of the node's declared option values.
VALUE_PARAMS = (
    "operation",
    "postProcessAction",
    "respondWith",
    "responseMode",
    "promptType",
    "emailFormat",
    "schemaType",
)
# Node types that legitimately have no incoming main connection.
ENTRY_SUFFIXES = ("Trigger", "stickyNote", "webhook", "emailReadImap", "lmChatAnthropic", "outputParserStructured")

_src_cache: dict[str, str] = {}


def src(node_type: str) -> str:
    if node_type not in _src_cache:
        parts = [read(f) for f in sorted(DIRS[node_type].rglob("*.js"))]
        for prefix, extra in EXTRA_SOURCES.items():
            if node_type.startswith(prefix) and extra.exists():
                parts.append(read(extra))
        _src_cache[node_type] = "".join(parts)
    return _src_cache[node_type]


def has_name(node_type: str, key: str) -> bool:
    return re.search(rf"name: ['\"]{re.escape(key)}['\"]", src(node_type)) is not None


def has_version(source: str, version: float) -> bool:
    if re.search(rf"version: \[[^\]]*\b{re.escape(str(version))}\b", source):
        return True
    return f"version: {version}" in source


def latest_version(source: str) -> float:
    """The newest version a node declares: its defaultVersion, else the highest listed version."""
    default = re.search(r"defaultVersion: ([0-9.]+)", source)
    if default:
        return float(default.group(1))
    listed = re.findall(r"\bversion: \[([0-9., ]+)\]|\bversion: ([0-9.]+)\b", source)
    numbers = [float(v) for group in listed for part in group if part for v in part.split(",") if v.strip()]
    return max(numbers)


def check_connections(wf: dict, names: list[str]) -> list[str]:
    probs = []
    for source, kinds in wf["connections"].items():
        if source not in names:
            probs.append(f"connection from unknown {source}")
        for outs in kinds.values():
            for out in outs:
                probs.extend(f"connection to unknown {c['node']}" for c in out if c["node"] not in names)
    return probs


def check_node(node: dict) -> list[str]:
    node_type = node["type"]
    if node_type not in DIRS:
        return [f"unknown type {node_type}"]
    probs = []
    source = src(node_type)
    if not has_version(source, node["typeVersion"]):
        probs.append(f"{node['name']}: version {node['typeVersion']} not found")
    newest = latest_version(source)
    if node["typeVersion"] < newest:
        probs.append(f"{node['name']}: uses version {node['typeVersion']}, newest is {newest} (update NODE_VERSIONS)")
    for key, value in node["parameters"].items():
        if not has_name(node_type, key):
            probs.append(f"{node['name']}: param {key} not in source")
        if key == "options" and isinstance(value, dict):
            probs.extend(f"{node['name']}: option {opt} not in source" for opt in value if not has_name(node_type, opt))
    if "inputSchema" in node["parameters"]:
        try:
            Draft202012Validator.check_schema(json.loads(node["parameters"]["inputSchema"]))
        except (ValueError, SchemaError) as e:
            probs.append(f"{node['name']}: invalid JSON Schema ({e})")
    for param in VALUE_PARAMS:
        value = node["parameters"].get(param)
        if isinstance(value, str) and not re.search(rf"value: ['\"]{re.escape(value)}['\"]", source):
            probs.append(f"{node['name']}: value {value} not in source")
    return probs


def check_wiring(wf: dict) -> list[str]:
    incoming = {
        c["node"] for kinds in wf["connections"].values() for outs in kinds.values() for out in outs for c in out
    }
    return [
        f"{n['name']} has no input"
        for n in wf["nodes"]
        if not n["type"].endswith(ENTRY_SUFFIXES) and n["name"] not in incoming
    ]


def check_workflow(path: Path) -> list[str]:
    wf = json.loads(read(path))
    names = [n["name"] for n in wf["nodes"]]
    probs = []
    if len(set(names)) != len(names):
        probs.append("duplicate node names")
    if len({n["id"] for n in wf["nodes"]}) != len(names):
        probs.append("duplicate ids")
    probs += check_connections(wf, names)
    for node in wf["nodes"]:
        probs += check_node(node)
    probs += check_wiring(wf)
    return probs


def main() -> int:
    if not BASE.is_dir() or not LC.is_dir():
        print("n8n node sources not found; run scripts/fetch-n8n-nodes.sh first", file=sys.stderr)
        return 2
    versions = ROOT / ".n8n-nodes/versions.txt"
    if versions.exists():
        print("Checked against " + ", ".join(read(versions).splitlines()))
    errors = 0
    for path in sorted((ROOT / "workflows").glob("*.json")):
        probs = check_workflow(path)
        print(("FAIL " if probs else "OK   ") + path.name)
        for p in probs:
            print(f"  {p}")
        errors += len(probs)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
