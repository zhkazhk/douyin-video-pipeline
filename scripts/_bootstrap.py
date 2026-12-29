"""让 `scripts/` 下的脚本在未安装 videokit 时也能导入它。

`scripts/` 目录下的脚本以 `python scripts/xxx.py` 方式运行时，
`sys.path[0]` 是 `scripts/`，因此 `import videokit` 会失败。这个模块把
项目根目录插到 `sys.path` 首位，使脚本既能「开箱即跑」，也能在
`pip install -e .` 之后正常工作。

用法（每个迁移过的脚本顶部一行）::

    import _bootstrap  # noqa: F401
    from videokit import FFmpegClient, load
"""
from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
