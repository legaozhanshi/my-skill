#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Render this skill into other agents' conventions.

One knowledge base, three packaging shapes:

  dsh        already installed at <dsh-home>/skills/bpm-expert.md  (nothing to do)
  claude     <out>/claude-code/bpm-expert/SKILL.md   directory layout, trimmed frontmatter
  generic    <out>/generic/bpm-expert.agents.md      no frontmatter, append to AGENTS.md
  mcp        <out>/mcp/bpm-expert.mcp.json           server config for any MCP client

Usage:
    python scripts/export_variant.py                 # -> out/multiagent/
    python scripts/export_variant.py --out D:\\share\\bpm

The only real difference between conventions is (a) where the file lives and
(b) which frontmatter keys are understood. The capability itself - the corpus
plus scripts/ask.py - is identical everywhere, so this script only rewrites the
wrapper and the shell entry points.
"""
import argparse
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL = os.path.join(ROOT, "SKILL.md")
PYFILE = os.path.join(ROOT, "runtime", "python.txt")

# Claude Code rejects unknown top-level frontmatter keys in some versions and
# ignores them in others; either way only name/description/allowed-tools are
# meaningful there, so emit exactly those.
CLAUDE_ALLOWED_TOOLS = "Bash, Read, Grep, Glob"

FRONTMATTER = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.S)


def read(path):
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return path


def split_front(text):
    m = FRONTMATTER.match(text)
    if not m:
        return {}, text
    meta = {}
    for line in m.group(1).splitlines():
        if ":" in line and not line.startswith((" ", "\t", "#")):
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip()
    return meta, text[m.end():]


def python_exe():
    try:
        p = read(PYFILE).strip()
        if p and os.path.isfile(p):
            return p
    except OSError:
        pass
    return "python"


def render(text, py):
    """Fill the two install-time placeholders.

    SKILL.md ships as a template on purpose: the install location differs per
    machine, so the checked-in file keeps {{BPM_EXPERT_HOME}} / {{PY}} and
    install.ps1 writes the rendered copy. Exporting from the template means the
    same substitution has to happen here.
    """
    return text.replace("{{BPM_EXPERT_HOME}}", ROOT).replace("{{PY}}", py)


def localize_commands(body, forward_slash=False):
    """Swap the cmd.exe entry point for a portable one.

    q.cmd is a cmd.exe batch file: fine for a human double-clicking in
    PowerShell, useless inside bash/zsh (Git Bash on Windows, macOS, Linux).
    python scripts/q.py is the portable equivalent - it sets UTF-8 on stdout
    itself instead of relying on `chcp`, and it works under any shell.
    """
    home = ROOT.replace("\\", "/") if forward_slash else ROOT
    esc = re.escape(ROOT)
    # "C:\...\bpm-expert\q.cmd"  ->  python "C:/.../bpm-expert/scripts/q.py"
    body = re.sub(r'"[^"\n]*?%s[^"\n]*?q\.cmd"' % esc,
                  lambda m: 'python "%s/scripts/q.py"' % home, body)
    # bare form without quotes
    body = re.sub(r'(?<!")[A-Za-z]:\\[^\s"\n]*?q\.cmd', 'python "%s/scripts/q.py"' % home, body)
    return body


def claude_variant(meta, body):
    name = meta.get("name", "bpm-expert")
    desc = meta.get("description", "").strip()
    when = meta.get("whenToUse", "").strip()
    if when and when not in desc:
        desc = "%s 何时使用：%s" % (desc.rstrip("。"), when)
    # Keep under the 1024-char cap and strip anything XML-ish.
    desc = re.sub(r"<[^>]+>", "", desc)[:1000]
    front = "---\nname: %s\ndescription: %s\nallowed-tools: %s\n---\n" % (
        name, desc, CLAUDE_ALLOWED_TOOLS)
    body = localize_commands(body, forward_slash=True)
    note = (
        "<!-- 安装位置：.claude/skills/bpm-expert/SKILL.md（项目级）"
        " 或 ~/.claude/skills/bpm-expert/SKILL.md（用户级） -->\n\n"
    )
    return front + "\n" + note + body.lstrip("\n")


def generic_variant(meta, body):
    name = meta.get("name", "bpm-expert")
    desc = meta.get("description", "").strip()
    when = meta.get("whenToUse", "").strip()
    body = localize_commands(body)
    head = (
        "<!-- 追加到项目 AGENTS.md / CLAUDE.md / .cursorrules 即可。\n"
        "     任何能执行 shell 的 agent 都能用：没有 skill 机制也无所谓，\n"
        "     只要它肯照着下面的命令去查。 -->\n\n"
        "## 子能力：%s\n\n%s\n\n适用时机：%s\n\n" % (name, desc, when)
    )
    return head + body.lstrip("\n")


def mcp_config(py, forward_slash=True):
    server = os.path.join(ROOT, "scripts", "mcp_server.py")
    if forward_slash:
        server = server.replace("\\", "/")
        py = py.replace("\\", "/")
    return {
        "mcpServers": {
            "bpm-expert": {
                "command": py,
                "args": [server],
                "env": {"PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"},
            }
        }
    }


def main():
    ap = argparse.ArgumentParser(description="export bpm-expert for other agents")
    ap.add_argument("--out", default=os.path.join(ROOT, "out", "multiagent"))
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()

    if not os.path.isfile(SKILL):
        sys.exit("SKILL.md not found: %s" % SKILL)
    py = python_exe()
    text = render(read(SKILL), py)
    meta, body = split_front(text)
    if "{{" in text:
        sys.exit("unresolved placeholders left in SKILL.md")

    made = []

    made.append(write(os.path.join(a.out, "claude-code", "bpm-expert", "SKILL.md"),
                      claude_variant(meta, body)))
    made.append(write(os.path.join(a.out, "generic", "bpm-expert.agents.md"),
                      generic_variant(meta, body)))
    made.append(write(os.path.join(a.out, "mcp", "bpm-expert.mcp.json"),
                      json.dumps(mcp_config(py), ensure_ascii=False, indent=2) + "\n"))

    if not a.quiet:
        print("exported %d files under %s" % (len(made), a.out))
        for p in made:
            print("  " + p)
        print("\n提示：claude-code 目录整体复制到 .claude/skills/ 下；")
        print("      mcp/*.json 合并进客户端的 mcpServers 配置；")
        print("      generic/*.md 追加到 AGENTS.md / CLAUDE.md。")


if __name__ == "__main__":
    main()
