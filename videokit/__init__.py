"""videokit —— 短视频自动化生产工具包。

把原本散落在 `scripts/` 里 23 个独立脚本中的公共逻辑收敛为可复用、可测试的模块：

* `videokit.config` —— 集中配置（路径 / 字体 / 编码规格 / 外部二进制），
  支持环境变量与 `videokit.config.json` 覆盖。
* `videokit.ffmpeg` —— FFmpeg 滤镜片段构造器 `F`、媒体探测器 `MediaInfo`
  与执行封装 `FFmpegClient`。

快速开始::

    from videokit import FFmpegClient, F, join, load

    cfg = load()
    client = FFmpegClient(cfg)

    info = client.probe("samples/内容1_买断vs租赁_算账.mp4")
    print(info.summary(), info.is_vertical())

    # 把任意素材适配成 1080x1920 竖屏
    args = ["-i", "in.mp4", "-vf",
            join(F.fit(cfg.video.width, cfg.video.height), F.pix_fmt(), F.fps(cfg.video.fps)),
            "out.mp4"]
    client.run(args)

命令行自检::

    python -m videokit config           # 打印生效配置 + 健康检查
    python -m videokit filters          # 列出可用滤镜片段
    python -m videokit probe <FILE>     # 探测媒体规格
"""
from __future__ import annotations

from .config import (
    CONFIG_FILENAME,
    ENV_PREFIX,
    PACKAGE_DIR,
    PROJECT_ROOT,
    Config,
    ConfigError,
    FontSpec,
    Paths,
    TTSConfig,
    VideoSpec,
    load,
    reload,
)
from .ffmpeg import (
    F,
    FFmpegClient,
    FFmpegError,
    FFprobeError,
    MediaInfo,
    chain,
    escape_filter_path,
    join,
    labeled,
)

__version__ = "0.1.0"

__all__ = [
    "__version__",
    # config
    "Config",
    "ConfigError",
    "FontSpec",
    "Paths",
    "TTSConfig",
    "VideoSpec",
    "load",
    "reload",
    "PACKAGE_DIR",
    "PROJECT_ROOT",
    "ENV_PREFIX",
    "CONFIG_FILENAME",
    # ffmpeg
    "F",
    "FFmpegClient",
    "FFmpegError",
    "FFprobeError",
    "MediaInfo",
    "chain",
    "join",
    "labeled",
    "escape_filter_path",
]
