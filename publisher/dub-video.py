"""给视频加云希配音（"小帅"声线近似）+ BGM 混音，生成配音版成品。

流程: make-voiceover.py 分段生成配音 → ffmpeg 混音（人声1.0 + BGM 0.10）

用法:
  python scripts/dub-video.py <视频> <字幕句子|用|分隔> [输出名] [--bgm | --no-bgm]

示例:
  python scripts/dub-video.py output/内容9_操作员不会告诉你.mp4 "操作员|不会告诉你的事|触屏这5个按钮你点错3个=卡纸预警" output/内容9_配音版.mp4

说明:
  - 默认（不加 flag）：仅混云希配音，不烧 BGM。BGM 改由抖音 App 内置音乐库在发布时选曲
    （曲库见 assets/bgm_pool.json，发布脚本会自动从曲库循环取歌并选入）。
  - 加 --bgm：沿用旧行为，把 assets/the-truth-that-you-leave.mp3 以 0.10 烧进文件。
  - 加 --no-bgm：显式仅混配音（同默认）。

备注:
  本脚本已迁移到 videokit。原先硬编码的 Python 解释器路径改由
  `videokit.config` 统一解析（可用环境变量 VIDEOKIT_TTS_PYTHON 覆盖），
  因此换机器时无需改代码。
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import _bootstrap  # noqa: F401  把项目根加入 sys.path，使 videokit 可导入
from videokit import FFmpegClient, FFmpegError, load


def _resolve(raw: str, root: Path) -> Path:
    """相对路径按项目根解析，绝对路径原样保留。"""
    path = Path(raw)
    return path if path.is_absolute() else root / path


def _default_output(video: Path) -> Path:
    """与原脚本一致：把路径里的 `.mp4` 换成 `_配音版.mp4`。"""
    return Path(str(video).replace(".mp4", "_配音版.mp4"))


def main() -> int:
    cfg = load()
    client = FFmpegClient(cfg)

    raw = sys.argv[1:]
    bgm_on = False
    if "--bgm" in raw:
        bgm_on = True
        raw.remove("--bgm")
    if "--no-bgm" in raw:
        bgm_on = False
        raw.remove("--no-bgm")
    if len(raw) < 2:
        print(__doc__)
        return 1

    video = _resolve(raw[0], cfg.paths.root)
    sentences = [s.strip() for s in raw[1].split("|") if s.strip()]
    if not sentences:
        print("✗ 没有解析到任何字幕句子", file=sys.stderr)
        return 1
    out = _resolve(raw[2], cfg.paths.root) if len(raw) > 2 else _default_output(video)

    if not video.exists():
        print(f"✗ 视频不存在: {video}", file=sys.stderr)
        return 1

    cfg.paths.ensure("voice")
    voice = cfg.paths.voice / "tmp_dub.mp3"

    try:
        # -- 1/3 配音 ------------------------------------------------------ #
        print("1/3 生成云希配音（小帅声线）…")
        result = subprocess.run(
            [str(cfg.tts.python_bin), str(Path(__file__).resolve().parent / "make-voiceover.py"),
             str(voice), "|".join(sentences)],
            cwd=str(cfg.paths.root),
        )
        if result.returncode != 0 or not voice.exists() or voice.stat().st_size == 0:
            print("✗ 配音生成失败", file=sys.stderr)
            return 1
        print(f"   配音时长: {client.duration(voice):.1f}s")

        # -- 2/3 混音 ------------------------------------------------------ #
        duration = client.duration(video)
        bgm = cfg.bgm_file if bgm_on else None
        if bgm_on:
            print(f"2/3 混音（配音1.0 + BGM 0.10），视频 {duration:.1f}s…")
        else:
            print(f"2/3 仅混云希配音（不烧BGM，BGM 改由抖音 App 内选曲），视频 {duration:.1f}s…")

        try:
            client.mix_audio(video, voice, out, bgm=bgm, bgm_volume=0.10,
                             duration=duration, label="混音")
        except FFmpegError as exc:
            print(f"  混音失败: {exc.tail}", file=sys.stderr)
            return 1

        # -- 3/3 收尾 ------------------------------------------------------ #
        print(f"3/3 ✓ 完成: {out} ({out.stat().st_size // 1048576}MB)")
        return 0
    finally:
        # 清理临时配音。刻意容错：成片已经产出，删不掉临时文件只是留个垃圾，
        # 不该因此让脚本以非零码退出（某些受限环境会拦截删除操作）。
        try:
            voice.unlink(missing_ok=True)
        except OSError as exc:
            print(f"  提示: 临时配音未能清理（{type(exc).__name__}）: {voice}", file=sys.stderr)


if __name__ == "__main__":
    raise SystemExit(main())
