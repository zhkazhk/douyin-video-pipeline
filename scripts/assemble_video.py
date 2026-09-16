#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
把「佳能 iRC3322L」四类素材拼接成一条完整的 9:16 口播成片：
  AI 动态镜头(开场钩子) -> 图1 B-roll(A3A4) -> 图2 B-roll(红头专色) -> 图3 B-roll(参数)
每段配一句云希解说，段间交叉淡入。BGM 不烧进文件(发布时选曲)。
"""
import os, subprocess, asyncio, tempfile

BASE = r"C:\Users\CCL\WorkBuddy\2026-08-11-09-28-52\assets\material\佳能iRC3322L"
FFMPEG = "ffmpeg"
PY = None
os.environ.setdefault("HTTPS_PROXY", "http://127.0.0.1:7897")
os.environ.setdefault("HTTP_PROXY", "http://127.0.0.1:7897")

AGNES = None
for f in os.listdir(os.path.join(BASE, "agnes")):
    if f.endswith(".mp4"):
        AGNES = os.path.join(BASE, "agnes", f)
        break
IMG1 = os.path.join(BASE, "图1_整机外观.png")
IMG2 = os.path.join(BASE, "图2_红头专色.png")
IMG3 = os.path.join(BASE, "图3_参数汇总.png")
OUTDIR = os.path.join(BASE, "成片")
os.makedirs(OUTDIR, exist_ok=True)

# (视频源[mp4 或 png], 该段云希解说)
SEGS = [
    (AGNES, "办公室换复印机，认准这台佳能 iRC3322L。"),
    (IMG1,   "A3、A4 都能打，一台顶两台。"),
    (IMG2,   "更关键的是红头专色复印，公章红头不偏色、不走样。"),
    (IMG3,   "每分钟 22 页，还带 Wi-Fi 和 U 盘直打，小办公室的性价比之选。"),
]


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print("STDERR:", r.stderr[-1200:])
        raise SystemExit(f"失败: {cmd[0]}")
    return r


def probe_dur(p):
    r = subprocess.run([FFMPEG.replace("ffmpeg", "ffprobe"), "-v", "error",
                        "-show_entries", "format=duration",
                        "-of", "default=nw=1:nk=1", p],
                       capture_output=True, text=True)
    return float(r.stdout.strip())


def tts(text, out):
    import edge_tts
    import time
    last = None
    for attempt in range(1, 4):
        try:
            async def _go():
                c = edge_tts.Communicate(text, "zh-CN-YunxiNeural", rate="+5%")
                await c.save(out)
            asyncio.run(_go())
            return
        except Exception as e:
            last = e
            print(f"    TTS 重试 {attempt}/3: {e}")
            time.sleep(3 * attempt)
    raise last


def make_img_clip(img, d, out):
    run([
        FFMPEG, "-y", "-loop", "1", "-t", f"{d:.3f}", "-i", img,
        "-filter_complex",
        "[0:v]split=2[bg][fg];"
        "[bg]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
        "gblur=sigma=45,format=yuv420p[bgb];"
        "[fg]scale=900:-1:flags=lanczos[fgc];"
        "[bgb][fgc]overlay=(W-w)/2:(H-h)/2[v0]",
        "-map", "[v0]", "-t", f"{d:.3f}", "-r", "24",
        "-c:v", "libx264", "-preset", "fast", "-crf", "23",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", out,
    ])


def make_agnes_clip(mp4, d, out):
    run([
        FFMPEG, "-y", "-i", mp4, "-t", f"{d:.3f}",
        "-filter_complex",
        "[0:v]split=2[bg][fg];"
        "[bg]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
        "gblur=sigma=45,format=yuv420p[bgb];"
        "[fg]scale=980:980:force_original_aspect_ratio=decrease[fgc];"
        "[bgb][fgc]overlay=(W-w)/2:(H-h)/2[v0]",
        "-map", "[v0]", "-t", f"{d:.3f}", "-r", "24",
        "-c:v", "libx264", "-preset", "fast", "-crf", "23",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", out,
    ])


def main():
    clips, durs, audios = [], [], []
    for i, (src, text) in enumerate(SEGS):
        a = os.path.join(OUTDIR, f"_seg{i}_vo.mp3")
        tts(text, a)
        d = probe_dur(a)
        # AI 开场最多取 6s
        if src == AGNES:
            d = min(d, 6.0)
        durs.append(d)
        c = os.path.join(OUTDIR, f"_seg{i}.mp4")
        if src.lower().endswith(".mp4"):
            make_agnes_clip(src, d, c)
        else:
            make_img_clip(src, d, c)
        clips.append(c); audios.append(a)
        print(f"  段{i}: 时长 {d:.2f}s -> {c}")

    x = 0.4
    offsets = []
    acc = 0.0
    for k in range(1, len(clips)):
        acc = sum(durs[:k]) - k * x
        offsets.append(acc)
    fc = ""
    fc += f"[0:v][1:v]xfade=transition=fade:duration={x}:offset={offsets[0]:.3f}[v01];"
    prev = "v01"
    for k in range(2, len(clips)):
        fc += f"[{prev}][{k}:v]xfade=transition=fade:duration={x}:offset={offsets[k-1]:.3f}[v{k:02d}];"
        prev = f"v{k:02d}"
    fc = fc.rstrip(";")
    last_label = prev

    total = sum(durs) - (len(clips) - 1) * x
    silent = os.path.join(OUTDIR, "_silent.mp4")
    inputs = []
    for c in clips:
        inputs += ["-i", c]
    run([
        FFMPEG, "-y", *inputs, "-filter_complex", fc,
        "-map", f"[{last_label}]", "-t", f"{total:.3f}",
        "-c:v", "libx264", "-preset", "fast", "-crf", "23",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", silent,
    ])

    # 音频顺序拼接
    listing = os.path.join(OUTDIR, "_audiolist.txt")
    with open(listing, "w", encoding="utf-8") as fh:
        for a in audios:
            fh.write(f"file '{a.replace(chr(92), '/')}'\n")
    full = os.path.join(OUTDIR, "_full.mp3")
    run([FFMPEG, "-y", "-f", "concat", "-safe", "0", "-i", listing,
         "-c:a", "libmp3lame", "-b:a", "192k", full])

    final = os.path.join(OUTDIR, "佳能iRC3322L_口播成片.mp4")
    run([FFMPEG, "-y", "-i", silent, "-i", full,
         "-map", "0:v:0", "-map", "1:a:0",
         "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", final])
    print("成片输出:", final, " 总时长≈", round(probe_dur(final), 2), "s")


if __name__ == "__main__":
    main()
