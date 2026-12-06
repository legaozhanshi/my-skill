#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MCP stdio server for the AWS6 BPM Expert knowledge base.

Why this exists
---------------
The DSH skill mechanism (`SKILL.md` + `skill` tool) is one vendor's convention.
An MCP server is a transport any client can speak: Claude Code, Cursor, Cline,
Windsurf, Continue, Zed, or a home-grown agent. Write the bridge once, reuse
everywhere.

Tools exposed
-------------
  bpm_search  search the 1954-chunk / 1033-page corpus of docs.awspaas.com
  bpm_api     look up SDK method signatures from the javadoc mirror

Protocol
--------
JSON-RPC 2.0 over stdin/stdout, one JSON object per line (MCP stdio transport).
No third-party dependencies: stdlib only, Python 3.8+.

    python scripts/mcp_server.py          # serves on stdio

Client config (Claude Code .mcp.json / Cursor mcp.json / Cline settings):

    {
      "mcpServers": {
        "bpm-expert": {
          "command": "<python>",
          "args": ["<this file>"]
        }
      }
    }
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASK = os.path.join(ROOT, "scripts", "ask.py")
PYFILE = os.path.join(ROOT, "runtime", "python.txt")

SERVER_INFO = {"name": "bpm-expert", "version": "1.1.0"}
PROTOCOL_VERSION = "2024-11-05"


def log(msg):
    """Diagnostics go to stderr; stdout is reserved for JSON-RPC frames."""
    if os.environ.get("BPM_MCP_DEBUG"):
        sys.stderr.write("[bpm-mcp] %s\n" % msg)
        sys.stderr.flush()


def python_exe():
    """Prefer the interpreter recorded at install time (may carry the deps)."""
    try:
        with open(PYFILE, "r", encoding="utf-8") as f:
            p = f.read().strip()
        if p and os.path.isfile(p):
            return p
    except OSError:
        pass
    return sys.executable


def run_ask(args):
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    proc = subprocess.run(
        [python_exe(), ASK] + args,
        capture_output=True, text=True, encoding="utf-8", errors="replace", env=env,
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()
        raise RuntimeError(detail or "ask.py exited with %d" % proc.returncode)
    return proc.stdout.strip()


TOOLS = [
    {
        "name": "bpm_search",
        "description": (
            "Search the local AWS PaaS 6.x (炎黄盈动) official documentation corpus "
            "(1033 pages / 1954 chunks crawled from docs.awspaas.com, plus 92 javadoc classes). "
            "Use this BEFORE writing any AWS6 process code: ask which event id to register, "
            "which API to call, how 会签/加签/定时任务/表单/BO are configured. "
            "Accepts Chinese or English. Returns ranked passages with source URLs."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Natural-language question or keywords, e.g. '会签 参与人 动态指定' or 'TASK_BEFORE_COMPLETE 校验'",
                },
                "top": {
                    "type": "integer",
                    "description": "How many passages to return (default 5, max 20)",
                    "minimum": 1,
                    "maximum": 20,
                    "default": 5,
                },
                "code_only": {
                    "type": "boolean",
                    "description": "Only return pages that contain code samples",
                    "default": False,
                },
                "version": {
                    "type": "string",
                    "description": "Lock to one doc version, e.g. '6.x'. Omit to search across versions with de-duplication.",
                },
            },
            "required": ["query"],
        },
    },
    {
        "name": "bpm_api",
        "description": (
            "Look up AWS SDK method signatures in the local javadoc mirror "
            "(92 classes / 1578 methods). Use when you already know a method name "
            "and need its exact signature, description and declaring class. "
            "Note: the public javadoc mirror does NOT contain BOAPI/TaskQueryAPI/ORGAPI "
            "signatures - for those, inspect real call sites in your own code base."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "description": "Method or class name, e.g. 'createProcessInstance', 'SDK.getBOAPI'",
                },
                "top": {
                    "type": "integer",
                    "description": "Max results (default 8)",
                    "minimum": 1,
                    "maximum": 30,
                    "default": 8,
                },
            },
            "required": ["name"],
        },
    },
]


def call_tool(name, args):
    if name == "bpm_search":
        q = (args.get("query") or "").strip()
        if not q:
            raise ValueError("query is required")
        cmd = [q, "--top", str(int(args.get("top") or 5)), "--json"]
        if args.get("code_only"):
            cmd.append("--code")
        if args.get("version"):
            cmd += ["--version", str(args["version"])]
        return run_ask(cmd)

    if name == "bpm_api":
        q = (args.get("name") or "").strip()
        if not q:
            raise ValueError("name is required")
        top = str(int(args.get("top") or 8))
        text = run_ask(["--api", q, "--top", top])
        # The public javadoc mirror only covers 92 classes and contains none of
        # the business API interfaces (BOAPI/ProcessAPI/TaskQueryAPI/...).
        # Falling back to the doc corpus beats returning an empty result.
        if "NO API HIT" in text:
            docs = run_ask([q, "--top", top])
            return (
                "javadoc 镜像里没有这个签名（镜像仅 92 个类，不含业务 API 接口）。\n"
                "已自动回落到文档语料检索：\n\n" + docs
            )
        return text

    raise ValueError("unknown tool: %s" % name)


def handle(msg):
    """Return a response dict, or None for notifications."""
    method = msg.get("method")
    mid = msg.get("id")
    params = msg.get("params") or {}

    if method == "initialize":
        return {
            "jsonrpc": "2.0", "id": mid,
            "result": {
                "protocolVersion": params.get("protocolVersion") or PROTOCOL_VERSION,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": SERVER_INFO,
            },
        }

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"tools": TOOLS}}

    if method == "tools/call":
        tool = params.get("name")
        try:
            text = call_tool(tool, params.get("arguments") or {})
            return {
                "jsonrpc": "2.0", "id": mid,
                "result": {"content": [{"type": "text", "text": text}], "isError": False},
            }
        except Exception as exc:  # surface the failure to the model, not the transport
            log("tool %s failed: %s" % (tool, exc))
            return {
                "jsonrpc": "2.0", "id": mid,
                "result": {"content": [{"type": "text", "text": "error: %s" % exc}], "isError": True},
            }

    if method in ("ping",):
        return {"jsonrpc": "2.0", "id": mid, "result": {}}

    if method and method.startswith("notifications/"):
        return None

    if mid is None:
        return None
    return {
        "jsonrpc": "2.0", "id": mid,
        "error": {"code": -32601, "message": "method not found: %s" % method},
    }


def main():
    log("serving from %s (python=%s)" % (ROOT, python_exe()))
    for raw in sys.stdin:
        raw = raw.strip()
        if not raw:
            continue
        try:
            msg = json.loads(raw)
        except ValueError as exc:
            sys.stdout.write(json.dumps({
                "jsonrpc": "2.0", "id": None,
                "error": {"code": -32700, "message": "parse error: %s" % exc},
            }) + "\n")
            sys.stdout.flush()
            continue

        resp = handle(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
