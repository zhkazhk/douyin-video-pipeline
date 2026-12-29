"""FFmpeg / FFprobe 的类型化封装与滤镜片段构造器。

过去 23 个脚本里有 47 处 `subprocess.run(['ffmpeg', ...])`，每处都自己拼命令、
自己判断 `returncode`、自己打印 `stderr[-400:]`。这里收敛为两层：

1. **`F`（滤镜片段构造器）** —— 纯函数，返回滤镜字符串，可自由用 `,` 串联成链、
   用 `;` 串联成图。不碰进程、不碰文件，因此**可以单元测试**。
2. **`FFmpegClient`** —— 负责执行：统一超时、错误捕获、日志、dry-run，
   并提供 `probe()` 取媒体信息、`burn_cover()` / `mix_audio()` 等高层操作。

用法::

    from videokit import FFmpegClient, F, chain, join

    client = FFmpegClient()
    print(client.probe("output/内容1.mp4").duration)
    client.run(["-i", "in.mp4", "-vf", join(F.scale(1080, 1920), F.pix_fmt()), "out.jpg"])
"""
from __future__ import annotations

import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Sequence

from .config import Config, ConfigError, VideoSpec, load

__all__ = [
    "F",
    "join",
    "chain",
    "labeled",
    "escape_filter_path",
    "FFmpegError",
    "FFprobeError",
    "MediaInfo",
    "FFmpegClient",
]


# --------------------------------------------------------------------------- #
# 滤镜图拼接工具
# --------------------------------------------------------------------------- #
def join(*parts: str) -> str:
    """用 `,` 把若干段滤镜串成一条链。

    会跳过空字符串，便于条件式构建::

        join(F.scale(1080, 1920), subtitle if subtitle else "", F.fps(24))
    """
    return ",".join(p for p in parts if p)


def chain(*parts: str) -> str:
    """用 `;` 把若干条链串成一张 filter_complex 图。"""
    return ";".join(p for p in parts if p)


def labeled(in_label: str | None, filters: str, out_label: str | None) -> str:
    """给一段滤镜加上输入/输出标签，如 `[0:v]scale=...[v0]`。"""
    head = f"[{in_label}]" if in_label else ""
    tail = f"[{out_label}]" if out_label else ""
    return f"{head}{filters}{tail}"


def escape_filter_path(path: str | Path) -> str:
    """转义滤镜参数中的文件路径。

    ffmpeg 的滤镜参数以 `:` 分隔，因此 `fontfile=C:/x/font.ttc` 会在 `C` 处被
    截断，报出与真实原因毫不相干的
    「No option name near '/x/font.ttc'」。实测有效的写法是
    **单引号包裹 + 冒号前加反斜杠**::

        fontfile='C\\:/x/font.ttc'

    （反斜杠、双反斜杠、仅加引号都不行。）

    不含冒号的相对路径原样返回，因此与历史脚本的滤镜串保持逐字一致。

    Args:
        path: 字体或其他资源路径。

    Returns:
        可安全嵌入滤镜串的路径字符串。
    """
    text = str(path).replace("\\", "/")
    if ":" not in text:
        return text
    escaped = text.replace("'", r"\'").replace(":", r"\:")
    return f"'{escaped}'"


# --------------------------------------------------------------------------- #
# 滤镜片段构造器
# --------------------------------------------------------------------------- #
class F:
    """FFmpeg 滤镜片段构造器。全部为静态纯函数，返回可直接拼接的字符串。"""

    # -- 视频几何 -------------------------------------------------------- #
    @staticmethod
    def scale(width: int, height: int, mode: str = "decrease") -> str:
        """等比缩放。`mode` 为 `decrease`（contain）或 `increase`（cover）。"""
        if mode not in {"decrease", "increase"}:
            raise ValueError("scale mode 必须是 'decrease' 或 'increase'")
        return f"scale={width}:{height}:force_original_aspect_ratio={mode}"

    @staticmethod
    def pad(width: int, height: int, color: str = "black") -> str:
        """居中补边至目标尺寸（常与 `scale(mode='decrease')` 配对）。"""
        return f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:{color}"

    @staticmethod
    def crop(width: int, height: int, x: str = "(iw-ow)/2", y: str = "(ih-oh)/2") -> str:
        """居中裁切（常与 `scale(mode='increase')` 配对）。"""
        return f"crop={width}:{height}:{x}:{y}"

    @staticmethod
    def fit(width: int, height: int, mode: str = "decrease", fill: str = "black") -> str:
        """一步到位把任意素材适配到目标画幅：contain 补边 / cover 裁切。"""
        if mode == "decrease":
            return join(F.scale(width, height, "decrease"), F.pad(width, height, fill))
        return join(F.scale(width, height, "increase"), F.crop(width, height))

    # -- 时间与帧率 ------------------------------------------------------ #
    @staticmethod
    def fps(value: int | float) -> str:
        return f"fps={value}"

    @staticmethod
    def trim(duration: float | None = None, start: float | None = None,
             reset_pts: bool = True) -> str:
        """截取时长。`reset_pts` 会附加 `setpts=PTS-STARTPTS` 使时间轴归零，
        多段拼接时必须开启，否则会出现黑帧 / 音画错位。"""
        parts: list[str] = []
        if duration is not None:
            parts.append(f"trim=duration={duration}")
        if start is not None:
            parts.append(f"trim=start={start}")
        if not parts:
            raise ValueError("trim 至少需要 duration 或 start")
        result = join(*parts)
        return join(result, "setpts=PTS-STARTPTS") if reset_pts else result

    @staticmethod
    def atrim(duration: float | None = None, start: float | None = None) -> str:
        parts: list[str] = []
        if duration is not None:
            parts.append(f"atrim=duration={duration}")
        if start is not None:
            parts.append(f"atrim=start={start}")
        if not parts:
            raise ValueError("atrim 至少需要 duration 或 start")
        return join(*parts)

    # -- 像素格式 -------------------------------------------------------- #
    @staticmethod
    def pix_fmt(value: str = "yuv420p") -> str:
        """统一像素格式。播放器兼容性关键，务必显式指定。"""
        return f"format={value}"

    @staticmethod
    def sar(value: str = "1") -> str:
        """设置采样宽高比。避免不同来源素材拼接后画面被拉伸。"""
        return f"setsar={value}"

    @staticmethod
    def anull() -> str:
        return "anull"

    # -- 字幕 ------------------------------------------------------------ #
    @staticmethod
    def drawtext(
        text: str,
        *,
        font: str | Path,
        size: int,
        y: float | int,
        color: str,
        border_width: int = 6,
        border_color: str = "black",
        x: str = "(w-text_w)/2",
        enable: str | None = None,
    ) -> str:
        """生成一段居中字幕滤镜。

        `y` 为相对高度的比例（如 `0.26` 表示画面 26% 处），会输出为 `y=h*0.26`，
        因此对任意分辨率都自适应。

        Args:
            text:         字幕文字，单引号会自动转义。
            font:         字体文件路径（绝对路径的冒号会自动转义）。
            size:         字号（像素）。
            y:            纵向位置比例，0~1。
            color:        文字颜色，如 `0xFFD500` / `white`。
            border_width: 描边宽度，越大越醒目。
            border_color: 描边颜色。
            x:            横向位置表达式，默认水平居中。
            enable:       出现时段表达式，如 `between(t,0,3)`。留空表示全程显示。
        """
        safe_text = text.replace("'", r"\'")
        parts = [
            f"drawtext=fontfile={escape_filter_path(font)}",
            f"text='{safe_text}'",
            f"fontsize={size}",
            f"fontcolor={color}",
            f"borderw={border_width}",
            f"bordercolor={border_color}",
            f"x={x}",
            f"y=h*{y}",
        ]
        if enable:
            parts.append(f"enable='{enable}'")
        return ":".join(parts)

    @staticmethod
    def between(t0: float, t1: float) -> str:
        """`drawtext` 的 enable 表达式：在 [t0, t1) 区间显示。"""
        return f"between(t,{t0},{t1})"

    # -- 拼接 ------------------------------------------------------------ #
    @staticmethod
    def concat(n: int, v: int = 1, a: int = 0) -> str:
        """拼接 n 段。`v=1` 含视频，`a=1` 含音频。"""
        if n < 1:
            raise ValueError("concat 的 n 至少为 1")
        return f"concat=n={n}:v={v}:a={a}"

    # -- 音频 ------------------------------------------------------------ #
    @staticmethod
    def volume(value: float) -> str:
        """音量倍率。配乐垫底常用 0.10~0.15。"""
        return f"volume={value}"

    @staticmethod
    def afade(direction: str, start: float, duration: float) -> str:
        """音频淡入/淡出，避免配乐突兀起止。"""
        if direction not in {"in", "out"}:
            raise ValueError("afade direction 必须是 'in' 或 'out'")
        return f"afade=t={direction}:st={start}:d={duration}"

    @staticmethod
    def apad(pad_dur: float = 2) -> str:
        """补静音。人声短于画面时用它撑满，防止尾部突然静音。"""
        return f"apad=pad_dur={pad_dur}"

    @staticmethod
    def amix(inputs: int, duration: str = "first", normalize: bool = False,
             dropout_transition: float = 0) -> str:
        """多路音频混合。

        `duration='first'` 表示以第一路（人声）时长为准；
        `normalize=False` 是关键 —— 默认的归一化会把每一路都压低，
        导致人声发闷。关闭后各轨保持原始增益。
        """
        return (
            f"amix=inputs={inputs}:duration={duration}"
            f":normalize={1 if normalize else 0}"
            f":dropout_transition={dropout_transition}"
        )


# --------------------------------------------------------------------------- #
# 错误类型
# --------------------------------------------------------------------------- #
class FFmpegError(RuntimeError):
    """ffmpeg 执行失败。`stderr` 保留完整输出，`tail` 为末段摘要。"""

    def __init__(self, message: str, *, cmd: Sequence[str] | None = None,
                 returncode: int | None = None, stderr: str = "", tail: int = 400) -> None:
        self.cmd = list(cmd or [])
        self.returncode = returncode
        self.stderr = stderr or ""
        self.tail = self.stderr[-tail:] if tail else self.stderr
        super().__init__(message)

    def __str__(self) -> str:  # pragma: no cover - 纯展示
        base = super().__str__()
        return f"{base}\n{self.tail}" if self.tail else base


class FFprobeError(RuntimeError):
    """ffprobe 执行失败或输出无法解析。"""


# --------------------------------------------------------------------------- #
# 媒体信息
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class MediaInfo:
    """ffprobe 的解析结果。字段在缺失时为 `None`，调用方无需自己解 JSON。"""

    path: Path
    duration: float = 0.0
    size: int = 0
    width: int | None = None
    height: int | None = None
    fps: float | None = None
    video_codec: str | None = None
    audio_codec: str | None = None
    has_video: bool = False
    has_audio: bool = False

    @property
    def resolution(self) -> str | None:
        if self.width is None or self.height is None:
            return None
        return f"{self.width}x{self.height}"

    @property
    def aspect(self) -> float | None:
        if not self.width or not self.height:
            return None
        return self.width / self.height

    def is_vertical(self, tolerance: float = 0.02) -> bool:
        """是否为竖屏（9:16 容差判断），用于发布前的规格校验。"""
        a = self.aspect
        return a is not None and abs(a - 9 / 16) < tolerance

    def summary(self) -> str:
        bits = [self.path.name, f"{self.duration:.2f}s"]
        if self.resolution:
            bits.append(self.resolution)
        if self.fps:
            bits.append(f"{self.fps:g}fps")
        return " | ".join(bits)


# --------------------------------------------------------------------------- #
# 客户端
# --------------------------------------------------------------------------- #
class FFmpegClient:
    """ffmpeg / ffprobe 执行封装。

    Args:
        config:  项目配置，默认 `videokit.config.load()`。
        ffmpeg:  ffmpeg 可执行文件路径，默认取配置。
        ffprobe: ffprobe 可执行文件路径，默认取配置。
        timeout: 单次调用超时（秒）。视频合成常需分钟级，默认 180s。
        dry_run: 为 True 时只打印命令不执行，用于确认参数是否正确。
        logger:  日志函数，默认 `print`。传 `lambda *_: None` 可静音。
    """

    def __init__(
        self,
        config: Config | None = None,
        *,
        ffmpeg: str | None = None,
        ffprobe: str | None = None,
        timeout: float = 180,
        dry_run: bool = False,
        logger: Callable[..., Any] | None = None,
        loglevel: str = "error",
        overwrite: bool = True,
    ) -> None:
        try:
            cfg = config or load()
        except ConfigError:
            raise
        self.config = cfg
        self.ffmpeg = ffmpeg or cfg.ffmpeg_bin
        self.ffprobe = ffprobe or cfg.ffprobe_bin
        self.timeout = timeout
        self.dry_run = dry_run
        self.log = logger if logger is not None else print
        self.loglevel = loglevel
        self.overwrite = overwrite

    # -- 属性 ------------------------------------------------------------ #
    @property
    def spec(self) -> VideoSpec:
        return self.config.video

    # -- 路径处理 -------------------------------------------------------- #
    @staticmethod
    def _p(path: str | Path) -> str:
        """把路径转为 ffmpeg 友好的正斜杠形式（Windows 下必要）。"""
        return str(path).replace("\\", "/")

    # -- 执行 ------------------------------------------------------------ #
    def build_args(self, args: Sequence[Any], *, use_ffprobe: bool = False) -> list[str]:
        """组装完整命令。

        ffprobe 走独立分支：它不接受 `-y`（覆盖输出）这类 ffmpeg 专有全局参数，
        早期版本把 `-y` 一并传过去会导致「Unrecognized option 'y'」而探测全挂。
        """
        if use_ffprobe:
            return [self.ffprobe] + [str(a) for a in args]

        cmd = [self.ffmpeg]
        if self.overwrite:
            cmd.append("-y")
        if self.loglevel:
            cmd += ["-v", self.loglevel]
        return cmd + [str(a) for a in args]

    def run(
        self,
        args: Sequence[Any],
        *,
        timeout: float | None = None,
        check: bool = True,
        label: str | None = None,
        use_ffprobe: bool = False,
    ) -> subprocess.CompletedProcess[str]:
        """执行 ffmpeg（或 ffprobe）。

        Args:
            args:      不含可执行文件本身的参数列表。
            timeout:   覆盖默认超时。
            check:     失败时是否抛 `FFmpegError`。需要自行容错时传 False。
            label:     日志前缀，便于批量任务中定位是哪一条挂了。
            use_ffprobe: 改用 ffprobe 执行。

        Returns:
            `CompletedProcess`，`stdout`/`stderr` 均为字符串。
        """
        cmd = self.build_args(args, use_ffprobe=use_ffprobe)

        if self.dry_run:
            self.log(f"[dry-run] {' '.join(cmd)}")
            return subprocess.CompletedProcess(cmd, 0, "", "")

        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout if timeout is not None else self.timeout,
            )
        except FileNotFoundError as exc:
            raise FFmpegError(
                f"找不到可执行文件 {cmd[0]!r}，请检查 VIDEOKIT_FFMPEG 配置"
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise FFmpegError(
                f"{label or 'ffmpeg'} 执行超时（{exc.timeout}s）", cmd=cmd
            ) from exc

        if check and result.returncode != 0:
            raise FFmpegError(
                f"{label or 'ffmpeg'} 执行失败 (exit {result.returncode})",
                cmd=cmd,
                returncode=result.returncode,
                stderr=result.stderr,
            )
        return result

    def ok(self, args: Sequence[Any], **kwargs: Any) -> bool:
        """执行并返回是否成功，失败时把 stderr 摘要打到日志。

        适合「批量任务里某一条失败也不想中断整批」的场景。
        """
        kwargs.pop("check", None)
        label = kwargs.get("label", "ffmpeg")
        try:
            self.run(args, check=True, **kwargs)
        except FFmpegError as exc:
            self.log(f"  ✗ {label}: {exc.tail}")
            return False
        return True

    # -- 探测 ------------------------------------------------------------ #
    def probe(self, path: str | Path) -> MediaInfo:
        """读取媒体信息。路径不存在时抛 `FFprobeError`。"""
        import json

        target = Path(path)
        if not target.exists():
            raise FFprobeError(f"文件不存在: {target}")

        result = self.run(
            ["-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", self._p(target)],
            check=False,
            use_ffprobe=True,
        )
        if result.returncode != 0:
            raise FFprobeError(f"ffprobe 失败: {target}\n{result.stderr[-300:]}")

        try:
            data = json.loads(result.stdout or "{}")
        except json.JSONDecodeError as exc:
            raise FFprobeError(f"ffprobe 输出无法解析: {target}") from exc

        fmt = data.get("format") or {}
        streams = data.get("streams") or []
        video = next((s for s in streams if s.get("codec_type") == "video"), None)
        audio = next((s for s in streams if s.get("codec_type") == "audio"), None)

        return MediaInfo(
            path=target,
            duration=float(fmt.get("duration") or 0.0),
            size=int(fmt.get("size") or 0),
            width=int(video["width"]) if video and video.get("width") else None,
            height=int(video["height"]) if video and video.get("height") else None,
            fps=self._parse_fps(video.get("avg_frame_rate") if video else None),
            video_codec=video.get("codec_name") if video else None,
            audio_codec=audio.get("codec_name") if audio else None,
            has_video=video is not None,
            has_audio=audio is not None,
        )

    @staticmethod
    def _parse_fps(raw: str | None) -> float | None:
        """把 `24/1` 形式的帧率字串转为 float。"""
        if not raw or raw == "0/0":
            return None
        if "/" in raw:
            num, _, den = raw.partition("/")
            try:
                d = float(den)
                return float(num) / d if d else None
            except ValueError:
                return None
        try:
            return float(raw)
        except ValueError:
            return None

    def duration(self, path: str | Path) -> float:
        """只取时长（常用快捷方法）。"""
        return self.probe(path).duration

    # ---------------------------------------------------------------- #
    # 滤镜图构建（纯函数，可单元测试，不触发进程）
    # ---------------------------------------------------------------- #
    @staticmethod
    def cover_graph(spec: VideoSpec, *, adapt_main: bool = False) -> str:
        """「封面烧入片头」的 filter_complex 图。

        思路：主视频先统一帧率并保留音轨；封面按 contain 补边到目标画幅、
        统一像素格式/宽高比/帧率；两段视频 concat 后再把音轨对齐上去。

        Args:
            adapt_main: 是否把主视频也适配到目标画幅。

        Note:
            `concat` 要求两段视频尺寸一致。因此当 `adapt_main=False`（默认）
            时，**主视频必须已经是目标分辨率**，否则 ffmpeg 会以
            「Could not open encoder before EOF」这类难懂的报错失败。
            `burn_cover()` 会预先探测并给出可读提示，无需依赖这个细节。
        """
        main_filters = F.fps(spec.fps)
        if adapt_main:
            main_filters = join(
                F.fit(spec.width, spec.height, "decrease"),
                F.pix_fmt(spec.pix_fmt),
                F.sar("1"),
                F.fps(spec.fps),
            )
        return chain(
            labeled("0:v", main_filters, "mainv"),
            labeled("0:a", F.anull(), "maina"),
            labeled("1:v", join(
                F.fit(spec.width, spec.height, "decrease"),
                F.pix_fmt(spec.pix_fmt),
                F.sar("1"),
                F.fps(spec.fps),
            ), "coverv"),
            # concat 需要两个输入标签，labeled() 只支持单输入，故这两条单独拼
            f"[coverv][mainv]{F.concat(2, v=1, a=0)}[catv]",
            f"[catv][maina]{F.concat(1, v=1, a=1)}[outv]",
        )

    @staticmethod
    def mix_graph(spec: VideoSpec, *, bgm: bool, bgm_volume: float | str = 0.10,
                  pad_dur: float | str = 2) -> str:
        """配音（可叠加垫底 BGM）混音图。

        `amix` 显式关闭归一化：默认的归一化会把每一路都按路数压低，
        两轨混音时人声会明显发闷。
        """
        if bgm:
            return chain(
                labeled("1:a", F.apad(pad_dur), "a1"),
                labeled("2:a", join(F.volume(bgm_volume), F.apad(pad_dur)), "b1"),
                f"[a1][b1]{F.amix(2, duration='first', normalize=False, dropout_transition=0)}[aout]",
            )
        return chain(labeled("1:a", F.apad(pad_dur), "aout"))

    # ---------------------------------------------------------------- #
    # 高层操作：本项目最常用的三种合成
    # ---------------------------------------------------------------- #
    def burn_cover(
        self,
        base: str | Path,
        cover: str | Path,
        out: str | Path,
        *,
        cover_duration: float = 0.5,
        adapt_main: bool = False,
        validate: bool = True,
        label: str | None = None,
    ) -> Path:
        """把一张封面图作为片头烧到视频最前面。

        成片首帧即封面，平台在信息流里抓取到的就是这张图。

        Args:
            base:   主体视频。
            cover:  封面图（建议已是目标画幅）。
            out:    输出路径。
            cover_duration: 封面停留时长。
            adapt_main: 主视频尺寸与目标不符时是否自动适配。
            validate: 是否预先探测主视频尺寸（关闭可省一次 ffprobe 调用）。

        Raises:
            FFmpegError: 主视频尺寸与目标不符且 `adapt_main=False`。

        Note:
            这里刻意做一次前置校验：`concat` 的尺寸不匹配在 ffmpeg 层会报成
            「Could not open encoder before EOF」之类与真实原因无关的错误，
            排查成本很高，不如在入口处直接说清楚。
        """
        spec = self.spec
        if validate and not adapt_main:
            try:
                info = self.probe(base)
            except FFprobeError:
                # 探测不了（文件缺失/损坏）就交给 ffmpeg 报错，保持错误语义一致
                info = None
            if info is not None and info.resolution and (info.width, info.height) != spec.size:
                raise FFmpegError(
                    f"主视频尺寸 {info.resolution} 与目标 {spec.resolution} 不一致，"
                    f"concat 会失败。请先转成 {spec.resolution}，或传 adapt_main=True 让"
                    f"本方法自动适配。",
                    cmd=["burn_cover", str(base)],
                )

        out_path = Path(out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        args = [
            "-i", self._p(base),
            "-loop", "1", "-t", str(cover_duration), "-i", self._p(cover),
            "-filter_complex", self.cover_graph(spec, adapt_main=adapt_main),
            "-map", "[outv]",
            *spec.encode_args(),
            self._p(out_path),
        ]
        self.run(args, label=label or f"burn_cover {out_path.name}")
        return out_path

    def mix_audio(
        self,
        video: str | Path,
        voice: str | Path,
        out: str | Path,
        *,
        bgm: str | Path | None = None,
        bgm_volume: float = 0.10,
        pad_dur: float = 2,
        duration: float | None = None,
        label: str | None = None,
    ) -> Path:
        """把配音（可选叠加垫底 BGM）混入视频，视频流直拷不重编码。

        Args:
            video:       画面来源。
            voice:       配音音轨。
            out:         输出路径。
            bgm:         垫底音乐，留空则只混配音。
            bgm_volume:  配乐音量倍率，默认 0.10（人声清晰、配乐若有若无）。
            pad_dur:     配音末尾补静音时长，防止画面未完声音先断。
            duration:    输出时长，默认取 `video` 的实际时长。

        Notes:
            使用 `-c:v copy` 避免二次压缩损失；`amix` 显式关闭归一化，
            否则两轨会被同时压低导致人声发闷。
        """
        spec = self.spec
        total = duration if duration is not None else self.duration(video)

        if bgm is not None:
            inputs = ["-i", self._p(video), "-i", self._p(voice), "-i", self._p(bgm)]
        else:
            inputs = ["-i", self._p(video), "-i", self._p(voice)]

        out_path = Path(out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        args = [
            *inputs,
            "-filter_complex", self.mix_graph(
                spec, bgm=bgm is not None, bgm_volume=bgm_volume, pad_dur=pad_dur
            ),
            "-map", "0:v", "-map", "[aout]",
            *spec.encode_args_video_copy(),
            "-t", str(total),
            self._p(out_path),
        ]
        self.run(args, label=label or f"mix_audio {out_path.name}")
        return out_path

    def render_cover_image(
        self,
        out: str | Path,
        text_specs: Sequence[dict[str, Any]],
        *,
        background: str | None = None,
        duration: float = 1,
        quality: int = 2,
        label: str | None = None,
    ) -> Path:
        """用纯色底 + 若干行文字生成一张竖屏封面图。

        Args:
            out:         输出 jpg 路径。
            text_specs:  每行文字的参数字典，透传给 `F.drawtext`，例如::

                [{"text": "维修师傅", "font": cfg.font_bold, "size": 130,
                  "y": 0.30, "color": cfg.brand_color, "border_width": 8}]

            background:  底色，默认取配置中的 `cover_bg`。
            quality:     jpg 质量（2 为高质量）。
        """
        spec = self.spec
        bg = background or self.config.cover_bg
        filters = join(*(F.drawtext(**kw) for kw in text_specs))

        out_path = Path(out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        args = [
            "-f", "lavfi", "-i", f"color=c={bg}:s={spec.width}x{spec.height}:d={duration}",
            "-vf", filters,
            "-frames:v", "1", "-update", "1", "-q:v", str(quality),
            self._p(out_path),
        ]
        self.run(args, label=label or f"cover {out_path.name}")
        return out_path


# --------------------------------------------------------------------------- #
# CLI: python -m videokit.ffmpeg
# --------------------------------------------------------------------------- #
def _main(argv: list[str] | None = None) -> int:
    """列出可用的滤镜片段，并可选地对一个视频做规格探测。"""
    import argparse

    parser = argparse.ArgumentParser(
        prog="python -m videokit.ffmpeg",
        description="列出 videokit 提供的 FFmpeg 滤镜片段构造器；传入文件则顺带探测其规格。",
    )
    parser.add_argument("--probe", metavar="FILE", default=None, help="探测该文件的媒体信息")
    parser.add_argument("--dry-run", action="store_true", help="探测时只打印命令不执行")
    args = parser.parse_args(argv)

    groups: dict[str, list[tuple[str, str]]] = {
        "视频几何": [
            ("scale(w, h, mode)", "等比缩放，mode 取 decrease(contain) / increase(cover)"),
            ("pad(w, h, color)", "居中补边至目标尺寸"),
            ("crop(w, h)", "居中裁切"),
            ("fit(w, h, mode, fill)", "一步适配到目标画幅（缩放+补边 或 缩放+裁切）"),
        ],
        "时间与帧率": [
            ("fps(n)", "统一帧率"),
            ("trim(duration, start, reset_pts)", "截取时长并归零时间轴"),
            ("atrim(duration, start)", "音频截取"),
        ],
        "像素格式": [
            ("pix_fmt(v)", "统一像素格式，默认 yuv420p"),
            ("sar(v)", "设置采样宽高比"),
            ("anull()", "音频直通占位"),
        ],
        "字幕": [
            ("drawtext(text, font, size, y, color, ...)", "居中字幕，y 为高度比例"),
            ("between(t0, t1)", "drawtext 的时段表达式"),
        ],
        "拼接": [("concat(n, v, a)", "拼接 n 段视频/音频")],
        "音频": [
            ("volume(v)", "音量倍率"),
            ("afade(direction, start, duration)", "淡入 / 淡出"),
            ("apad(pad_dur)", "补静音撑满画面"),
            ("amix(inputs, duration, normalize)", "多路混音（默认关闭归一化）"),
        ],
    }

    print("videokit 滤镜片段构造器（均为纯函数，返回字符串）")
    print("=" * 72)
    for group, items in groups.items():
        print(f"\n{group}")
        for name, desc in items:
            print(f"  F.{name:<42} {desc}")
    print("\n组合方式：join(a, b) 用 ',' 串联成链；chain(x, y) 用 ';' 串联成图")
    print("示例：join(F.fit(1080, 1920), F.pix_fmt(), F.fps(24))")

    if args.probe:
        print()
        try:
            client = FFmpegClient(dry_run=args.dry_run)
            info = client.probe(args.probe)
        except (FFprobeError, FFmpegError) as exc:
            print(f"探测失败: {exc}", file=sys.stderr)
            return 1
        print(f"文件      {info.path}")
        print(f"时长      {info.duration:.2f}s")
        print(f"尺寸      {info.resolution or '未知'}")
        print(f"帧率      {f'{info.fps:g}' if info.fps else '未知'}")
        print(f"编码      v={info.video_codec} a={info.audio_codec}")
        print(f"竖屏      {'是' if info.is_vertical() else '否'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
