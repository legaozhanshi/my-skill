#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Cross-platform CLI entry point for the AWS6 BPM Expert.

q.cmd only works from cmd.exe; this wrapper works from any shell (bash, zsh,
PowerShell, Git Bash, CI) because it forces UTF-8 on the Python side instead of
relying on `chcp`.

    python scripts/q.py "会签 参与人 怎么指定" --top 5
    python scripts/q.py --api createProcessInstance

Equivalent to `scripts/ask.py` plus stdout encoding fixes.
"""
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

# Windows consoles default to GBK; wrap stdout/stderr so Chinese passages and
# the arrows/CJK in snippets never raise UnicodeEncodeError.
for name in ("stdout", "stderr"):
    stream = getattr(sys, name)
    try:
        if hasattr(stream, "buffer"):
            setattr(sys, name, io.TextIOWrapper(
                stream.buffer, encoding="utf-8", errors="replace", line_buffering=True))
    except Exception:
        pass

import ask  # noqa: E402  (path set up above)

if __name__ == "__main__":
    ask.main()
