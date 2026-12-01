#!/usr/bin/env python3
"""按精确 argv 结束本项目的 uvicorn 开发服务器（避免 pkill -f 误伤执行命令的 shell）。"""
from __future__ import annotations

import glob
import os
import signal
import sys


def main() -> int:
    killed: list[int] = []
    for cmdline_path in glob.glob("/proc/[0-9]*/cmdline"):
        try:
            raw = open(cmdline_path, "rb").read()
        except OSError:
            continue
        args = raw.split(b"\0")
        args = [a.decode("utf-8", "ignore") for a in args if a]
        is_uvicorn = any(a.endswith("uvicorn") or a.endswith("uvicorn.py") for a in args) and "app.main:app" in args
        is_vite = any(a.endswith("vite.js") or a.endswith("vite/bin/vite.js") for a in args)
        if is_uvicorn or is_vite:
            pid = int(cmdline_path.split("/")[2])
            if pid == os.getpid():
                continue
            try:
                os.kill(pid, signal.SIGTERM)
                killed.append(pid)
            except ProcessLookupError:
                pass
    print("killed dev server pids:", killed or "none")
    return 0


if __name__ == "__main__":
    sys.exit(main())
