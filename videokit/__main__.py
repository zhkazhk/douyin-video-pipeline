"""videokit 命令行入口。

用法::

    python -m videokit config          打印最终生效的配置 + 健康检查
    python -m videokit config --json   以 JSON 输出（便于脚本消费）
    python -m videokit filters         列出可用的 FFmpeg 滤镜片段
    python -m videokit probe FILE      探测某个视频/音频的规格

设计说明：之所以单独提供 `__main__.py`，是因为 `videokit/__init__.py` 会
预先导入 `config` 与 `ffmpeg`。若直接用 `python -m videokit.config`，
runpy 会检测到模块已在 `sys.modules` 中并打印 RuntimeWarning；经此入口
分发子命令则不会产生该噪声。
"""
from __future__ import annotations

import sys

USAGE = """videokit —— 短视频自动化生产工具包

用法:
  python -m videokit config [--json]       打印生效配置 + 健康检查
  python -m videokit filters               列出可用的 FFmpeg 滤镜片段
  python -m videokit probe <FILE>          探测媒体规格
"""


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in {"-h", "--help", "help"}:
        print(USAGE)
        return 0

    command, rest = args[0], args[1:]

    if command == "config":
        from .config import _main
        return _main(rest)

    if command == "filters":
        from .ffmpeg import _main
        return _main(rest)

    if command == "probe":
        from .ffmpeg import _main
        return _main(["--probe", *rest])

    print(f"未知子命令: {command}\n", file=sys.stderr)
    print(USAGE)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
