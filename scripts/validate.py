"""Check every workflow against the n8n node definitions.

Checks node types, versions, parameter and option names, allowed values,
connections, that every node is wired in, and n8n's sticky note guidelines. Run scripts/fetch-n8n-nodes.sh first.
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


# Node sources fetched by scripts/fetch-n8n-nodes.sh: one folder per supported n8n release line
# (override the parent folder with N8N_NODES_DIR). A template must work on every line.
NODES = Path(os.environ.get("N8N_NODES_DIR", ROOT / ".n8n-nodes"))
LINES = sorted(p.name for p in NODES.iterdir() if (p / "n8n-nodes-base").is_dir()) if NODES.is_dir() else []
BASE = Path("n8n-nodes-base/dist/nodes")
LC = Path("n8n-nodes-langchain/dist/nodes")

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

_src_cache: dict[tuple[str, str], str] = {}


def src(line: str, node_type: str) -> str:
    if (line, node_type) not in _src_cache:
        parts = [read(f) for f in sorted((NODES / line / DIRS[node_type]).rglob("*.js"))]
        for prefix, extra in EXTRA_SOURCES.items():
            if node_type.startswith(prefix) and (NODES / line / extra).exists():
                parts.append(read(NODES / line / extra))
        _src_cache[line, node_type] = "".join(parts)
    return _src_cache[line, node_type]


def has_name(source: str, key: str) -> bool:
    return re.search(rf"name: ['\"]{re.escape(key)}['\"]", source) is not None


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
    for line in LINES:
        probs += [f"[{line}] {p}" for p in check_node_on(node, src(line, node_type))]
    # Newest version that every supported line ships, so the template imports everywhere.
    newest = min(latest_version(src(line, node_type)) for line in LINES)
    if node["typeVersion"] < newest:
        probs.append(f"{node['name']}: uses version {node['typeVersion']}, newest on all lines is {newest}")
    return probs


def check_node_on(node: dict, source: str) -> list[str]:
    if not source:
        return [f"{node['name']}: node type missing"]
    probs = []
    if not has_version(source, node["typeVersion"]):
        probs.append(f"{node['name']}: version {node['typeVersion']} not found")
    for key, value in node["parameters"].items():
        if not has_name(source, key):
            probs.append(f"{node['name']}: param {key} not in source")
        if key == "options" and isinstance(value, dict):
            probs.extend(f"{node['name']}: option {opt} not in source" for opt in value if not has_name(source, opt))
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


# n8n template sticky note guidelines:
# https://docs.n8n.io/contribute/create-templates/sticky-note-guidelines/
OVERVIEW_COLOR, SECTION_COLOR = 1, 7
OVERVIEW_WORDS = (100, 300)
SECTION_MAX_WORDS = 50
SECTIONS_FROM_NODES = 4


def words(text: str) -> int:
    return len(re.findall(r"\w+(?:['\u2019-]\w+)*", text))


def box(note: dict) -> tuple[float, float, float, float]:
    (x, y), p = note["position"], note["parameters"]
    return x, y, x + p.get("width", 240), y + p.get("height", 160)


def check_notes(wf: dict) -> list[str]:
    notes = [n for n in wf["nodes"] if n["type"] == "n8n-nodes-base.stickyNote"]
    nodes = [n for n in wf["nodes"] if n not in notes]
    overviews = [n for n in notes if n["parameters"].get("color", 1) == OVERVIEW_COLOR]
    sections = [n for n in notes if n["parameters"].get("color") == SECTION_COLOR]
    probs = []
    if len(overviews) != 1:
        return [f"needs exactly one yellow overview note, found {len(overviews)}"]
    ov = overviews[0]
    text = ov["parameters"]["content"]
    probs += [f"overview note lacks '{h}'" for h in ("### How it works", "### Setup") if h not in text]
    if not OVERVIEW_WORDS[0] <= words(text) <= OVERVIEW_WORDS[1]:
        probs.append(f"overview note has {words(text)} words, wants {OVERVIEW_WORDS[0]}-{OVERVIEW_WORDS[1]}")
    if any(n["position"][0] < ov["position"][0] or n["position"][1] < ov["position"][1] for n in wf["nodes"]):
        probs.append("overview note is not in the top-left corner")
    probs += [
        f"{n['name']}: section notes stay under {SECTION_MAX_WORDS} words"
        for n in sections
        if words(n["parameters"]["content"]) >= SECTION_MAX_WORDS
    ]
    if len(nodes) >= SECTIONS_FROM_NODES:
        boxes = [box(n) for n in sections]
        for n in nodes:
            cx, cy = n["position"][0] + 40, n["position"][1] + 40
            if not any(x0 <= cx <= x1 and y0 <= cy <= y1 for x0, y0, x1, y1 in boxes):
                probs.append(f"{n['name']} is not inside a section note")
        probs += [
            "section notes overlap"
            for i, a in enumerate(boxes)
            for b in boxes[i + 1 :]
            if a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]
        ]
    return probs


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
    probs += check_notes(wf)
    return probs


def main() -> int:
    if not LINES:
        print("n8n node sources not found; run scripts/fetch-n8n-nodes.sh first", file=sys.stderr)
        return 2
    versions = NODES / "versions.txt"
    if versions.exists():
        print("Checked against " + "; ".join(read(versions).splitlines()))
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
