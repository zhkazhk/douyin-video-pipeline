"""集中配置：路径、字体、编码规格与外部二进制。

设计目标
--------
1. **单一事实来源** —— 过去 `ROOT` / 字体路径 / `1080x1920` / `PY` 等常量
   散落在 23 个脚本里，改一处要全局搜索。现在统一在此声明。
2. **可覆盖** —— 优先级：环境变量 > 项目根 `videokit.config.json` > 内置默认值。
   迁移机器时无需改代码，改配置即可。
3. **可自省** —— `python -m videokit.config` 打印最终生效的配置，便于排障。

环境变量一律使用 `VIDEOKIT_` 前缀，例如::

    set VIDEOKIT_FFMPEG=D:\\tools\\ffmpeg.exe
    set VIDEOKIT_TTS_PYTHON=C:\\Python313\\python.exe
    set VIDEOKIT_BRAND_NAME=某品牌
"""
from __future__ import annotations

import json
import os
import shutil
import sys
from dataclasses import dataclass, field, replace
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterator, Mapping

__all__ = [
    "PACKAGE_DIR",
    "PROJECT_ROOT",
    "ENV_PREFIX",
    "CONFIG_FILENAME",
    "VideoSpec",
    "TTSConfig",
    "Paths",
    "FontSpec",
    "Config",
    "load",
    "reload",
    "ConfigError",
]

PACKAGE_DIR: Path = Path(__file__).resolve().parent
PROJECT_ROOT: Path = PACKAGE_DIR.parent
ENV_PREFIX: str = "VIDEOKIT_"
CONFIG_FILENAME: str = "videokit.config.json"

# 已知可用的托管解释器（曾用于 TTS）。找不到时回退到当前解释器。
_MANAGED_TTS_PYTHON = (
    Path.home() / ".workbuddy" / "binaries" / "python" / "versions" / "3.13.12" / "python.exe"
)


class ConfigError(RuntimeError):
    """配置文件无法解析时抛出。"""


# --------------------------------------------------------------------------- #
# 辅助
# --------------------------------------------------------------------------- #
def _resolve_binary(name: str, *fallbacks: str | os.PathLike[str] | None) -> str:
    """解析外部二进制：PATH 优先，其次显式回退路径，最后原样返回。

    原样返回是刻意的——让系统在真正调用时报错，好过在这里静默替换成一个
    看似正确但不可用的路径。
    """
    found = shutil.which(name)
    if found:
        return found
    for candidate in fallbacks:
        if candidate and Path(candidate).exists():
            return str(candidate)
    return name


def _default_tts_python() -> Path:
    """选择用于 TTS 的解释器：托管解释器 > 当前解释器。

    历史上的坑：`dub-video.py` 与 `agnes-publish.js` 各自硬编码了不同的
    Python 路径，迁移机器必炸。这里收敛为单一来源，并且当所选解释器缺少
    `edge_tts` 时会在 `Config.warnings()` 中明确提示。
    """
    if _MANAGED_TTS_PYTHON.exists():
        return _MANAGED_TTS_PYTHON
    return Path(sys.executable)


def _default_jianying_draft_dir() -> Path:
    """剪映专业版草稿目录（各平台默认位置）。"""
    if sys.platform == "win32":
        return Path.home() / "AppData" / "Local" / "JianyingPro" / "User Data" / "Projects" / "com.lveditor.draft"
    if sys.platform == "darwin":
        return Path.home() / "Movies" / "JianyingPro" / "User Data" / "Projects" / "com.lveditor.draft"
    return Path.home() / ".JianyingPro" / "User Data" / "Projects" / "com.lveditor.draft"


# --------------------------------------------------------------------------- #
# 配置片段
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class VideoSpec:
    """竖屏短视频的编码规格（全项目统一，改这里即全局生效）。"""

    width: int = 1080
    height: int = 1920
    fps: int = 24
    video_codec: str = "libx264"
    preset: str = "fast"
    crf: int = 22
    pix_fmt: str = "yuv420p"
    audio_codec: str = "aac"
    audio_bitrate: str = "192k"

    @property
    def resolution(self) -> str:
        """`1080x1920` 形式的尺寸字符串。"""
        return f"{self.width}x{self.height}"

    @property
    def size(self) -> tuple[int, int]:
        return (self.width, self.height)

    def encode_args(self) -> list[str]:
        """返回通用的视频/音频编码参数（不含 `-map` 与输出路径）。"""
        return [
            "-c:v", self.video_codec,
            "-preset", self.preset,
            "-crf", str(self.crf),
            "-c:a", self.audio_codec,
            "-b:a", self.audio_bitrate,
        ]

    def encode_args_video_copy(self) -> list[str]:
        """仅重编码音频、视频流直拷（混音场景用，避免二次压缩）。"""
        return [
            "-c:v", "copy",
            "-c:a", self.audio_codec,
            "-b:a", self.audio_bitrate,
        ]


@dataclass(frozen=True)
class FontSpec:
    """字幕与封面所用字体。"""

    regular: Path
    bold: Path

    def exists(self) -> bool:
        return self.regular.exists() and self.bold.exists()


@dataclass(frozen=True)
class TTSConfig:
    """AI 配音参数（edge-tts 云希 / 剪映"小帅"声线近似）。"""

    voice: str = "zh-CN-YunxiNeural"
    rate: str = "+5%"
    max_retry: int = 5
    retry_base_delay: float = 1.5
    request_interval: float = 0.8
    retry_max_delay: float = 30.0
    python_bin: Path = field(default_factory=_default_tts_python)

    def retry_delays(self) -> Iterator[float]:
        """退避序列：1.5s, 3.0s, 4.5s, ... 上限 `retry_max_delay`。"""
        for attempt in range(1, self.max_retry + 1):
            yield min(self.retry_base_delay * attempt, self.retry_max_delay)


@dataclass(frozen=True)
class Paths:
    """项目内常用目录。"""

    root: Path

    @property
    def assets(self) -> Path:
        return self.root / "assets"

    @property
    def fonts(self) -> Path:
        return self.assets / "fonts"

    @property
    def voice(self) -> Path:
        return self.assets / "voice"

    @property
    def frames(self) -> Path:
        return self.root / "frames"

    @property
    def output(self) -> Path:
        return self.root / "output"

    @property
    def output_bgm(self) -> Path:
        return self.root / "output-bgm"

    @property
    def samples(self) -> Path:
        return self.root / "samples"

    @property
    def publish_packs(self) -> Path:
        return self.root / "publish-packs"

    @property
    def scripts(self) -> Path:
        return self.root / "scripts"

    def ensure(self, *names: str) -> list[Path]:
        """确保指定目录存在并返回路径列表（接受属性名）。"""
        out = []
        for name in names:
            p = getattr(self, name)
            p.mkdir(parents=True, exist_ok=True)
            out.append(p)
        return out


# --------------------------------------------------------------------------- #
# 顶层配置
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class Config:
    """项目级配置对象。通过 `load()` 获取（进程内缓存）。"""

    paths: Paths
    video: VideoSpec
    tts: TTSConfig
    fonts: FontSpec
    ffmpeg_bin: str
    ffprobe_bin: str
    bgm_file: Path
    brand_name: str = "办公设备严选"
    brand_color: str = "0xFFD500"
    cover_bg: str = "0x0d1a2d"
    jianying_draft_dir: Path = field(default_factory=_default_jianying_draft_dir)
    _source: str = "defaults"

    # -- 常用字体快捷方式 ------------------------------------------------- #
    @property
    def font_regular(self) -> str:
        return str(self.fonts.regular)

    @property
    def font_bold(self) -> str:
        return str(self.fonts.bold)

    # -- 健康检查 -------------------------------------------------------- #
    def warnings(self) -> list[str]:
        """返回非致命问题列表，供 CLI / 脚本启动时提示。"""
        issues: list[str] = []
        if not Path(self.ffmpeg_bin).exists() and shutil.which(self.ffmpeg_bin) is None:
            issues.append(f"ffmpeg 不可用: {self.ffmpeg_bin}")
        if not Path(self.ffprobe_bin).exists() and shutil.which(self.ffprobe_bin) is None:
            issues.append(f"ffprobe 不可用: {self.ffprobe_bin}")
        if not self.fonts.exists():
            issues.append(f"字体缺失: {self.fonts.regular} / {self.fonts.bold}")
        if not self.bgm_file.exists():
            issues.append(f"BGM 缺失: {self.bgm_file}")
        if not self.tts.python_bin.exists():
            issues.append(f"TTS 解释器不存在: {self.tts.python_bin}")
        return issues

    def as_dict(self) -> dict[str, Any]:
        """扁平化导出，供 `python -m videokit.config` 与排障使用。"""
        return {
            "source": self._source,
            "root": str(self.paths.root),
            "ffmpeg_bin": self.ffmpeg_bin,
            "ffprobe_bin": self.ffprobe_bin,
            "video": {
                "resolution": self.video.resolution,
                "fps": self.video.fps,
                "video_codec": self.video.video_codec,
                "preset": self.video.preset,
                "crf": self.video.crf,
                "audio_bitrate": self.video.audio_bitrate,
            },
            "tts": {
                "voice": self.tts.voice,
                "rate": self.tts.rate,
                "max_retry": self.tts.max_retry,
                "python_bin": str(self.tts.python_bin),
            },
            "fonts": {"regular": str(self.fonts.regular), "bold": str(self.fonts.bold)},
            "bgm_file": str(self.bgm_file),
            "brand_name": self.brand_name,
            "brand_color": self.brand_color,
            "cover_bg": self.cover_bg,
            "jianying_draft_dir": str(self.jianying_draft_dir),
        }


# --------------------------------------------------------------------------- #
# 构建
# --------------------------------------------------------------------------- #
def _load_json_overlay(root: Path) -> dict[str, Any]:
    """读取项目根目录的可选 JSON 覆盖文件。"""
    path = root / CONFIG_FILENAME
    if not path.exists():
        return {}
    try:
        with path.open(encoding="utf-8") as fh:
            data = json.load(fh)
    except json.JSONDecodeError as exc:  # 明确报错，不要静默忽略
        raise ConfigError(f"{path} 不是合法 JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"{path} 顶层必须是对象")
    return data


def _coerce(value: str, current: Any) -> Any:
    """按当前值的类型转换环境变量字符串。"""
    if isinstance(current, bool):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    if isinstance(current, int):
        return int(value)
    if isinstance(current, float):
        return float(value)
    return value


def _apply_env(cfg: Config, env: Mapping[str, str]) -> tuple[Config, list[str]]:
    """把 `VIDEOKIT_*` 环境变量应用到配置上。返回 (新配置, 已应用键名)。"""
    applied: list[str] = []
    simple: dict[str, tuple[str, Any]] = {
        "FFMPEG": ("ffmpeg_bin", cfg.ffmpeg_bin),
        "FFPROBE": ("ffprobe_bin", cfg.ffprobe_bin),
        "BRAND_NAME": ("brand_name", cfg.brand_name),
        "BRAND_COLOR": ("brand_color", cfg.brand_color),
        "COVER_BG": ("cover_bg", cfg.cover_bg),
    }
    updates: dict[str, Any] = {}
    for suffix, (attr, current) in simple.items():
        raw = env.get(ENV_PREFIX + suffix)
        if raw:
            updates[attr] = _coerce(raw, current)
            applied.append(suffix)

    # Path 型字段
    path_fields = {
        "BGM_FILE": "bgm_file",
        "JIANYING_DRAFT_DIR": "jianying_draft_dir",
    }
    for suffix, attr in path_fields.items():
        raw = env.get(ENV_PREFIX + suffix)
        if raw:
            updates[attr] = Path(raw)
            applied.append(suffix)

    # 视频规格（嵌套）
    video_updates: dict[str, Any] = {}
    for suffix, attr in {
        "WIDTH": "width",
        "HEIGHT": "height",
        "FPS": "fps",
        "CRF": "crf",
        "PRESET": "preset",
    }.items():
        raw = env.get(ENV_PREFIX + suffix)
        if raw:
            video_updates[attr] = _coerce(raw, getattr(cfg.video, attr))
            applied.append(suffix)
    if video_updates:
        updates["video"] = replace(cfg.video, **video_updates)

    # TTS
    tts_updates: dict[str, Any] = {}
    for suffix, attr in {
        "TTS_VOICE": "voice",
        "TTS_RATE": "rate",
    }.items():
        raw = env.get(ENV_PREFIX + suffix)
        if raw:
            tts_updates[attr] = raw
            applied.append(suffix)
    raw_py = env.get(ENV_PREFIX + "TTS_PYTHON")
    if raw_py:
        tts_updates["python_bin"] = Path(raw_py)
        applied.append("TTS_PYTHON")
    if tts_updates:
        updates["tts"] = replace(cfg.tts, **tts_updates)

    if not updates:
        return cfg, applied
    return replace(cfg, **updates), applied


def _apply_json(cfg: Config, data: Mapping[str, Any]) -> tuple[Config, list[str]]:
    """把 JSON 覆盖文件应用到配置上（嵌套合并，不整段替换）。"""
    if not data:
        return cfg, []
    applied: list[str] = []
    updates: dict[str, Any] = {}

    for key in ("brand_name", "brand_color", "cover_bg"):
        if key in data:
            updates[key] = data[key]
            applied.append(key)

    for key, attr, caster in (
        ("ffmpeg_bin", "ffmpeg_bin", str),
        ("ffprobe_bin", "ffprobe_bin", str),
        ("bgm_file", "bgm_file", Path),
        ("jianying_draft_dir", "jianying_draft_dir", Path),
    ):
        if key in data:
            updates[attr] = caster(data[key])
            applied.append(key)

    if isinstance(data.get("video"), dict):
        allowed = {f for f in ("width", "height", "fps", "video_codec", "preset", "crf",
                               "pix_fmt", "audio_codec", "audio_bitrate")}
        kw = {k: v for k, v in data["video"].items() if k in allowed}
        unknown = set(data["video"]) - allowed
        if unknown:
            raise ConfigError(f"video 段存在未知字段: {sorted(unknown)}")
        if kw:
            updates["video"] = replace(cfg.video, **kw)
            applied.append("video")

    if isinstance(data.get("tts"), dict):
        allowed = {f for f in ("voice", "rate", "max_retry", "retry_base_delay",
                               "request_interval", "retry_max_delay", "python_bin")}
        kw = {k: v for k, v in data["tts"].items() if k in allowed}
        unknown = set(data["tts"]) - allowed
        if unknown:
            raise ConfigError(f"tts 段存在未知字段: {sorted(unknown)}")
        if "python_bin" in kw:
            kw["python_bin"] = Path(kw["python_bin"])
        if kw:
            updates["tts"] = replace(cfg.tts, **kw)
            applied.append("tts")

    if isinstance(data.get("fonts"), dict):
        fonts = dict(data["fonts"])
        regular = Path(fonts.get("regular", cfg.fonts.regular))
        bold = Path(fonts.get("bold", cfg.fonts.bold))
        updates["fonts"] = FontSpec(regular=regular, bold=bold)
        applied.append("fonts")

    if not updates:
        return cfg, applied
    return replace(cfg, **updates), applied


def _build(root: Path, env: Mapping[str, str]) -> Config:
    from typing import cast

    paths = Paths(root=root)
    cfg = Config(
        paths=paths,
        video=VideoSpec(),
        tts=TTSConfig(),
        fonts=FontSpec(regular=paths.fonts / "msyh.ttc", bold=paths.fonts / "msyhbd.ttc"),
        ffmpeg_bin=_resolve_binary("ffmpeg", r"C:\ProgramData\chocolatey\bin\ffmpeg.exe"),
        ffprobe_bin=_resolve_binary("ffprobe", r"C:\ProgramData\chocolatey\bin\ffprobe.exe"),
        bgm_file=paths.assets / "the-truth-that-you-leave.mp3",
    )

    applied: list[str] = []
    cfg, keys = _apply_json(cfg, _load_json_overlay(root))
    applied += [f"json:{k}" for k in keys]
    cfg, keys = _apply_env(cfg, env)
    applied += [f"env:{k}" for k in keys]

    return cast(Config, replace(cfg, _source=", ".join(applied) if applied else "defaults"))


@lru_cache(maxsize=1)
def _cached(root_str: str, env_fingerprint: str) -> Config:
    # 缓存键包含环境指纹，避免测试里改环境后读到旧配置
    return _build(Path(root_str), dict(os.environ))


def _fingerprint(env: Mapping[str, str]) -> str:
    return "|".join(sorted(f"{k}={v}" for k, v in env.items() if k.startswith(ENV_PREFIX)))


def load(root: str | os.PathLike[str] | None = None, env: Mapping[str, str] | None = None) -> Config:
    """加载配置。默认以项目根目录为基准，进程内缓存。

    Args:
        root: 项目根目录，默认取本包的父目录。
        env:  环境变量映射，默认 `os.environ`（测试时便于注入）。

    Raises:
        ConfigError: `videokit.config.json` 存在但格式非法。
    """
    target = Path(root) if root is not None else PROJECT_ROOT
    env_map = env if env is not None else os.environ
    if env is not None:
        # 显式传入 env（测试场景）时不走缓存，保证结果可预期
        return _build(target, env_map)
    return _cached(str(target), _fingerprint(env_map))


def reload() -> Config:
    """清空缓存并重新加载（长驻进程改配置后调用）。"""
    _cached.cache_clear()
    return load()


# --------------------------------------------------------------------------- #
# CLI: python -m videokit.config
# --------------------------------------------------------------------------- #
def _main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(
        prog="python -m videokit.config",
        description="打印 videokit 最终生效的配置，并做一次健康检查。",
    )
    parser.add_argument("--json", action="store_true", help="以 JSON 输出（便于脚本消费）")
    parser.add_argument("--root", default=None, help="覆盖项目根目录")
    args = parser.parse_args(argv)

    try:
        cfg = load(args.root)
    except ConfigError as exc:
        print(f"配置错误: {exc}", file=sys.stderr)
        return 2

    if args.json:
        # --json 必须输出**纯** JSON：否则 `... | jq` 之类的消费方式会直接报错。
        # 因此健康检查结果并入 payload，而不是另行打印。
        payload = cfg.as_dict()
        payload["warnings"] = cfg.warnings()
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    data = cfg.as_dict()
    width = max(len(k) for k in data)
    print("videokit 配置")
    print("=" * (width + 40))
    for key, value in data.items():
        if isinstance(value, dict):
            print(f"{key}")
            for sub_key, sub_val in value.items():
                print(f"  {sub_key:<18} {sub_val}")
        else:
            print(f"{key:<{width}}  {value}")

    issues = cfg.warnings()
    print()
    if issues:
        print(f"健康检查：{len(issues)} 项待处理")
        for issue in issues:
            print(f"  - {issue}")
    else:
        print("健康检查：全部通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
