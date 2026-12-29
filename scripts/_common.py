"""跨平台路径与字体解析 —— 所有生成脚本共用。

目标：换一台电脑 clone 下来就能跑，不再依赖作者本机的绝对路径。

约定
----
* 仓库根目录 = 本文件所在目录的上一级；
* 可用环境变量 ``PROJ_ROOT`` 覆盖仓库根；
* 生成物落在 ``samples/``（成片）与 ``publish-packs/``（投放包）——
  这两个目录与 ``publisher/`` 下发布脚本读取的位置一致；
* 中间产物落在 ``work/``（已被 .gitignore 忽略）；
* 中文字体优先取 ``assets/fonts/`` 下的文件，其次按平台常见位置查找，
  也可用环境变量 ``FONT_PATH`` 指定。
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

# --------------------------------------------------------------------------- #
# 目录
# --------------------------------------------------------------------------- #
ROOT: Path = Path(
    os.environ.get("PROJ_ROOT") or Path(__file__).resolve().parent.parent
).resolve()

SAMPLES: Path = ROOT / "samples"          # 成片输出，发布脚本从这里取视频
PACKS: Path = ROOT / "publish-packs"      # 投放包 JSON，发布脚本从这里取文案
WORK_ROOT: Path = ROOT / "work"           # 中间产物（mp3/png/临时 mp4）
ASSETS: Path = ROOT / "assets"            # 仓库自带素材（封面样例等）

for _d in (SAMPLES, PACKS, WORK_ROOT):
    _d.mkdir(parents=True, exist_ok=True)


# --------------------------------------------------------------------------- #
# 字体
# --------------------------------------------------------------------------- #
#: 各平台常见中文字体，按优先级排列
_FONT_CANDIDATES = [
    # Windows
    r"C:\Windows\Fonts\simhei.ttf",          # 黑体（原项目主用）
    r"C:\Windows\Fonts\msyhbd.ttc",          # 微软雅黑 Bold
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\simsun.ttc",
    # macOS
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/Library/Fonts/Arial Unicode.ttf",
    # Linux
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]


def find_font() -> str:
    """返回可用的中文字体路径。

    查找顺序：
    1. 环境变量 ``FONT_PATH``（或 ``PIPELINE_FONT``）
    2. ``assets/fonts/`` 下的任意字体文件
    3. 各平台常见字体路径

    Raises:
        FileNotFoundError: 都找不到时给出明确指引。
    """
    env = os.environ.get("FONT_PATH") or os.environ.get("PIPELINE_FONT")
    if env:
        if not os.path.exists(env):
            raise FileNotFoundError(f"FONT_PATH 指向的文件不存在: {env}")
        return env

    local_dir = ASSETS / "fonts"
    if local_dir.is_dir():
        for pat in ("*.ttf", "*.ttc", "*.otf"):
            found = sorted(local_dir.glob(pat))
            if found:
                return str(found[0])

    for cand in _FONT_CANDIDATES:
        if os.path.exists(cand):
            return cand

    raise FileNotFoundError(
        "找不到可用的中文字体。请任选一种方式解决：\n"
        "  1) 把任意中文 .ttf/.ttc 放到 assets/fonts/ 下\n"
        "  2) 设置环境变量 FONT_PATH=<字体文件路径>\n"
        "  Linux 可执行: sudo apt-get install -y fonts-noto-cjk"
    )


def ensure_parent(path: str | os.PathLike[str]) -> str:
    """确保目标文件的父目录存在，返回原路径（便于链式调用）。"""
    parent = os.path.dirname(os.path.abspath(str(path)))
    os.makedirs(parent, exist_ok=True)
    return str(path)
