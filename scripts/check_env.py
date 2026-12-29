#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""环境自检 —— 换一台机器后先跑这个，确认全流程依赖是否齐备。

用法::

    python scripts/check_env.py

分两块检查：
  [生成] Python / edge-tts / Pillow / FFmpeg / 中文字体
  [发布] Node.js / playwright-core / Chrome(Edge)

生成环节缺依赖时会以非零码退出；发布环节缺失只告警（不跑发布就不影响）。
"""
from __future__ import annotations

import importlib.util
import shutil
import subprocess
import sys

from _common import ROOT, find_font

GREEN = "\033[32m"
RED = "\033[31m"
YELLOW = "\033[33m"
RESET = "\033[0m"


def mark(ok: bool, text: str, warn_only: bool = False) -> bool:
    """打印一行检查结果；返回是否通过（warn_only 时不因失败返回 False）。"""
    if ok:
        print(f"  {GREEN}✓{RESET} {text}")
    else:
        tag = "!" if warn_only else "✗"
        color = YELLOW if warn_only else RED
        print(f"  {color}{tag}{RESET} {text}")
    return ok or warn_only


def has_module(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


def node_cmd(args: list[str]) -> subprocess.CompletedProcess[str] | None:
    """在仓库根目录下执行 node 命令；找不到 node 时返回 None。"""
    node = shutil.which("node")
    if not node:
        return None
    try:
        return subprocess.run(
            [node, *args], cwd=str(ROOT), capture_output=True, text=True, timeout=30
        )
    except (OSError, subprocess.TimeoutExpired):
        return None


def main() -> int:
    print(f"仓库根目录: {ROOT}")
    print(f"Python {sys.version.split()[0]}  @ {sys.executable}")

    print("\n[生成环节]")
    mark(sys.version_info >= (3, 10), f"Python 版本 >= 3.10（当前 {sys.version.split()[0]}）")
    mark(has_module("edge_tts"), "edge-tts（AI 配音）—— 缺则 pip install -r requirements.txt")
    mark(has_module("PIL"), "Pillow（文字卡片 / 封面）—— 缺则 pip install -r requirements.txt")
    mark(shutil.which("ffmpeg") is not None, "ffmpeg 在 PATH 中")
    mark(shutil.which("ffprobe") is not None, "ffprobe 在 PATH 中")

    font = None
    try:
        font = find_font()
    except FileNotFoundError:
        pass
    mark(
        font is not None,
        f"中文字体: {font}" if font else
        "中文字体未找到 —— 放一个 .ttf/.ttc 到 assets/fonts/，或设置 FONT_PATH",
    )

    print("\n[发布环节]（只有要自动发布才需要）")
    node_res = node_cmd(["-v"])
    mark(node_res is not None and node_res.returncode == 0,
         f"Node.js {node_res.stdout.strip() if node_res else '未安装'}", warn_only=True)

    if node_res is not None:
        pw = node_cmd(["-e", "require('playwright-core'); console.log('ok')"])
        mark(pw is not None and pw.returncode == 0,
             "playwright-core —— 缺则在仓库根执行 npm install", warn_only=True)

        chrome = node_cmd(["-e", "const b=require('./publisher/_browser.js'); console.log(b.CHROME_PATH||'')"])
        path = (chrome.stdout or "").strip() if chrome else ""
        mark(bool(path), f"Chrome 可执行文件: {path}" if path else
             "未找到 Chrome —— 可设置 CHROME_PATH 环境变量", warn_only=True)

    print("\n完成。若生成环节全为 ✓，即可运行: python scripts/gen_pitfalls.py")
    return 0 if font and has_module("edge_tts") and has_module("PIL") else 1


if __name__ == "__main__":
    raise SystemExit(main())
