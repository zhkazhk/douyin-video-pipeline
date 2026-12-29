#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
把剪贴板里的佳能 iRC3322L 三张产品图，分别做成四类可交付素材：
  1) B-roll 补充镜头   -> broll/图N_broll.mp4  (1080x1920, 3s, 模糊背景+居中主体+轻微浮动+淡入淡出)
  2) 封面图(9:16/3:4) -> covers/图N_cover_*.png (图1/图3)
  3) 卖点快闪视频     -> flash/卖点快闪.mp4 (三图 3s 交叉淡入, 云希配音, 不烧BGM)
  4) AI 图生视频另走 VideoGen 工具(本脚本不处理)

构图统一用「重模糊放大背景 + 居中清晰主体」，规避源图仅 ~320px 放大发虚的问题。

前置条件：需自备三张产品图，放在
  assets/material/佳能iRC3322L/图1_整机外观.png / 图2_红头专色.png / 图3_参数汇总.png
"""
import os, subprocess, asyncio, json

from _common import ROOT

BASE = os.path.join(ROOT, "assets", "material", "佳能iRC3322L")
IMG1 = os.path.join(BASE, "图1_整机外观.png")
IMG2 = os.path.join(BASE, "图2_红头专色.png")
IMG3 = os.path.join(BASE, "图3_参数汇总.png")

FFMPEG = "ffmpeg"

# 若所在网络访问 edge-tts 需要代理，请自行设置 HTTPS_PROXY 环境变量，
# 例如：set HTTPS_PROXY=http://127.0.0.1:7897 （本脚本不再硬编码代理地址）


def run(cmd):
    print("+", " ".join(cmd)[:300])
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print("STDERR:", r.stderr[-1500:])
        raise SystemExit(f"命令失败: {cmd[0]}")
    return r


def compose_core(idx, blur=45, fg_w=820):
    """返回一段 filter 子句，把输入 [idx:v] 合成到 1080x1920 画布，输出 [v{idx}]。"""
    return (
        f"[{idx}:v]split=2[bg{idx}][fg{idx}];"
        f"[bg{idx}]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
        f"gblur=sigma={blur},format=yuv420p[bg{idx}b];"
        f"[fg{idx}]scale={fg_w}:-1:flags=lanczos[fg{idx}c];"
        f"[bg{idx}b][fg{idx}c]overlay=(W-w)/2:(H-h)/2[v{idx}]"
    )


def make_broll(img, out, dur=3.0, fg_w=760):
    run([
        FFMPEG, "-y", "-loop", "1", "-i", img, "-t", str(dur), "-r", "24",
        "-filter_complex", compose_core(0, blur=45, fg_w=fg_w) +
        f";[v0]fade=in:st=0:d=0.25,fade=out:st={dur-0.25:.2f}:d=0.25[v0f]",
        "-map", "[v0f]",
        "-c:v", "libx264", "-preset", "fast", "-crf", "23", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", out,
    ])
    print("  写出 B-roll:", out)


def make_cover(img, out, w, h, fg_w=860):
    run([
        FFMPEG, "-y", "-loop", "1", "-i", img, "-frames:v", "1",
        "-filter_complex",
        f"[0:v]split=2[bg][fg];"
        f"[bg]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},"
        f"gblur=sigma=45,format=yuv420p[bgb];"
        f"[fg]scale={fg_w}:-1:flags=lanczos[fgc];"
        f"[bgb][fgc]overlay=(W-w)/2:(H-h)/2[out]",
        "-map", "[out]", "-c:v", "png", "-frames:v", "1", out,
    ])
    print("  写出封面:", out)


def probe_dur(path):
    r = subprocess.run(
        [FFMPEG.replace("ffmpeg", "ffprobe"), "-v", "error",
         "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", path],
        capture_output=True, text=True,
    )
    return float(r.stdout.strip())


def tts(text, out):
    import edge_tts
    async def _go():
        comm = edge_tts.Communicate(text, "zh-CN-YunxiNeural", rate="+5%")
        await comm.save(out)
    asyncio.run(_go())
    print("  配音完成:", out, "时长≈", round(probe_dur(out), 2), "s")


def make_flash(imgs, out, vo_text):
    # 1) 先出配音，按配音时长反推每段时长
    vo = out.replace(".mp4", "_配音.mp3")
    tts(vo_text, vo)
    vo_dur = probe_dur(vo)
    x = 0.4  # xfade 时长
    d = (vo_dur + 2 * x) / 3.0  # 每段时长
    total = 3 * d - 2 * x
    od1 = d - x
    od2 = 2 * d - 2 * x

    inputs = []
    for im in imgs:
        inputs += ["-loop", "1", "-t", f"{d:.3f}", "-i", im]

    filters = [compose_core(i) for i in range(len(imgs))]
    chain = "[v0][v1]xfade=transition=fade:duration=0.4:offset={:.3f}[v01];".format(od1)
    chain += "[v01][v2]xfade=transition=fade:duration=0.4:offset={:.3f}[outv]".format(od2)
    fc = ";".join(filters) + ";" + chain

    silent = out.replace(".mp4", "_silent.mp4")
    run([
        FFMPEG, "-y", *inputs, "-filter_complex", fc,
        "-map", "[outv]", "-t", f"{total:.3f}",
        "-c:v", "libx264", "-preset", "fast", "-crf", "23",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", silent,
    ])
    # 2) 混入配音(不烧BGM)
    run([
        FFMPEG, "-y", "-i", silent, "-i", vo,
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", out,
    ])
    print("  写出快闪视频:", out)


def main():
    missing = [p for p in (IMG1, IMG2, IMG3) if not os.path.exists(p)]
    if missing:
        raise SystemExit(
            "缺少源图（本脚本处理的是已有产品图，不负责生成）：\n  "
            + "\n  ".join(missing)
            + f"\n请把它们放到 {BASE} 后重试。"
        )
    os.makedirs(os.path.join(BASE, "broll"), exist_ok=True)
    os.makedirs(os.path.join(BASE, "covers"), exist_ok=True)
    os.makedirs(os.path.join(BASE, "flash"), exist_ok=True)

    # 任务1: B-roll x3
    print("== 1) B-roll 补充镜头 ==")
    make_broll(IMG1, os.path.join(BASE, "broll", "图1_整机外观_broll.mp4"))
    make_broll(IMG2, os.path.join(BASE, "broll", "图2_红头专色_broll.mp4"))
    make_broll(IMG3, os.path.join(BASE, "broll", "图3_参数汇总_broll.mp4"))

    # 任务2: 封面 (图1/图3, 9:16 + 3:4)
    print("== 2) 封面图 ==")
    make_cover(IMG1, os.path.join(BASE, "covers", "图1_封面_9x16.png"), 1080, 1920)
    make_cover(IMG1, os.path.join(BASE, "covers", "图1_封面_3x4.png"), 1080, 1440)
    make_cover(IMG3, os.path.join(BASE, "covers", "图3_封面_9x16.png"), 1080, 1920)
    make_cover(IMG3, os.path.join(BASE, "covers", "图3_封面_3x4.png"), 1080, 1440)

    # 任务3: 卖点快闪视频
    print("== 3) 卖点快闪视频 ==")
    vo_text = ("佳能 iRC3322L：A3、A4 都能打；红头专色不偏色；"
               "22 页每分，带 Wi-Fi 和 U 盘直打。")
    make_flash([IMG1, IMG2, IMG3],
               os.path.join(BASE, "flash", "卖点快闪.mp4"), vo_text)

    print("全部完成。")


if __name__ == "__main__":
    main()
