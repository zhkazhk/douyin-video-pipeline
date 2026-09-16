#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
10秒短视频生成器模板（真实设备/人物素材）
------------------------------------------------------------
底片：一段约 10s 的真实拍摄视频，裁切到 1080x1920 后做背景。
画面：底片 + 烧录黄字常驻标题 + 三段按时间切换的字幕。
配音：edge-tts 云希 zh-CN-YunxiNeural rate+5%（替换底片原声）。
时长：严格 10.0s。

内容红线：标题/字幕/正文永不出现具体型号；
地域年限人设句禁用具体地名/年数 → 人设用"干了大半辈子...维修"。

用法：
1. 把本文件复制到目标项目的 scripts/ 下并重命名，例如 scripts/gen_墨盒的3个真相_10s.py。
2. 修改下面的 TOPIC / SRC_VIDEO / TITLE_TEXT / VO / CAPTIONS / TITLE_DY / BODY / TAGS。
3. 运行：C:/Python314/python.exe scripts/gen_墨盒的3个真相_10s.py
"""
import os, subprocess, asyncio, json, shutil

# 自动以脚本所在目录的上级作为项目根目录（脚本放在 <project>/scripts/ 下）
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FFMPEG = "ffmpeg"
FFPROBE = "ffprobe"
FONT = "C:/Windows/Fonts/simhei.ttf"

TOPIC = "复印机的3个坑_10s"        # ← 改成当前主题
SRC_VIDEO = os.path.join(ROOT, "video-publish-agent", "output", "agnes", "agnes_video_1787204710.mp4")  # ← 底片路径

SAMPLES = os.path.join(ROOT, "video-publish-agent", "samples")
PACKS = os.path.join(ROOT, "video-publish-agent", "publish-packs")
WORK = os.path.join(ROOT, "assets", "material", TOPIC)
os.makedirs(WORK, exist_ok=True)
os.makedirs(SAMPLES, exist_ok=True)
os.makedirs(PACKS, exist_ok=True)

# 不设置代理，避免走已关闭的 7897 死代理导致 TTS 失败
for k in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
    os.environ.pop(k, None)

TOTAL = 10.0  # 目标时长（秒）

# ---------- 文案（严守红线）----------
TITLE_TEXT = "复印机的3个坑"          # 顶部常驻黄字标题
VO = ("复印机3个坑，新手记牢：一别光看机器价，二别乱加碳粉，"
      "三提示更换别慌。省下的都是钱。")
# 三段字幕（按时间点切换，与配音大致对应）
CAPTIONS = [
    (0.0, 3.4, "① 别光看机器价，耗材才是大头"),
    (3.4, 6.7, "② 别乱加碳粉，选错烧坏显影仓"),
    (6.7, 10.0, "③ 提示更换别慌，多是计数到期"),
]
BRAND = "办公设备严选"

TITLE_DY = "复印机的3个坑，新手一踩一个准"
BODY = ("干了大半辈子复印机维修，今天说点实在的。买复印机，这3个坑新手一踩一个准：\n"
        "1️⃣ 别光看机器便宜，耗材才是大头，月打几千张，粉和鼓比机器还贵\n"
        "2️⃣ 碳粉不是通用的，选错碳粉漏粉烧坏显影仓，机器直接报废\n"
        "3️⃣ 提示更换耗材先别急，很多是计数到期或废粉仓满，清一下还能打很久\n"
        "你踩过哪个坑？评论区聊聊。\n"
        "#办公设备 #复印机 #避坑 #维修师傅")
TAGS = ["办公设备", "复印机", "避坑", "维修师傅"]
# 注意：把上面所有文案按你的主题修改；务必检查无型号/无具体地域年限句。


# ---------- 工具 ----------
def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print("STDERR:", r.stderr[-2000:])
        raise SystemExit(f"失败: {cmd[0]}")
    return r

def probe_dur(p):
    r = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format=duration",
                        "-of", "default=nw=1:nk=1", p], capture_output=True, text=True)
    return float(r.stdout.strip())

def tts(text, out):
    import time
    last = None
    for attempt in range(1, 4):
        try:
            async def _go():
                import edge_tts
                c = edge_tts.Communicate(text, "zh-CN-YunxiNeural", rate="+5%")
                await c.save(out)
            asyncio.run(_go())
            return
        except Exception as e:
            last = e
            print(f"    TTS 重试 {attempt}/3: {e}")
            time.sleep(3 * attempt)
    raise last


def main():
    print(f"═══ 生成「{TOPIC}」10秒版（真实设备素材）═══")
    # 字体相对路径（避免 C:/ 冒号被 ffmpeg 当分隔符）
    font_rel = os.path.relpath(os.path.join(WORK, "simhei.ttf"), ROOT).replace("\\", "/")
    shutil.copyfile(FONT, os.path.join(WORK, "simhei.ttf"))
    print("  字体:", font_rel)

    # 配音
    vo = os.path.join(WORK, "_vo.mp3")
    tts(VO, vo)
    vdur = probe_dur(vo)
    print(f"  配音时长: {vdur:.2f}s")

    # 底片放大裁切 + 烧字幕 → 纯视频 10s
    vid = os.path.join(WORK, "_vid.mp4")
    dt = []
    dt.append(
        f"drawtext=fontfile='{font_rel}':text='{TITLE_TEXT}':"
        f"fontcolor=yellow:fontsize=82:x=(w-tw)/2:y=110:"
        f"shadowcolor=black:shadowx=4:shadowy=4:enable='between(t,0,{TOTAL})'"
    )
    for (a, b, txt) in CAPTIONS:
        dt.append(
            f"drawtext=fontfile='{font_rel}':text='{txt}':"
            f"fontcolor=white:fontsize=52:x=(w-tw)/2:y=1640:"
            f"shadowcolor=black:shadowx=3:shadowy=3:enable='between(t,{a},{b})'"
        )
    filter_v = (f"scale=1080:1920:force_original_aspect_ratio=increase,"
                f"crop=1080:1920," + ",".join(dt))
    run([FFMPEG, "-y", "-i", SRC_VIDEO, "-t", f"{TOTAL:.3f}",
         "-vf", filter_v,
         "-r", "24", "-c:v", "libx264", "-preset", "fast", "-crf", "22",
         "-pix_fmt", "yuv420p", "-movflags", "+faststart", vid])
    print("  视频底片烧录完成:", vid)

    # 混音：原声丢弃，用云希配音（不足 10s 处静音补齐）
    final = os.path.join(SAMPLES, f"{TOPIC}.mp4")
    run([FFMPEG, "-y", "-i", vid, "-i", vo,
         "-filter_complex", "[1:a]apad[a]",
         "-map", "0:v", "-map", "[a]",
         "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
         "-shortest", "-t", f"{TOTAL:.3f}", final])
    fdur = probe_dur(final)
    print(f"  成片: {final}  时长≈{fdur:.2f}s")

    # 投放包
    pack = {
        "video": {"file": "复印机的3个坑_10s.mp4", "name": "复印机的3个坑_10s"},
        "posts": [{
            "platform": "douyin",
            "title": TITLE_DY,
            "candidates": [TITLE_DY],
            "body": BODY,
            "tags": TAGS,
        }],
        "_meta": {
            "type": "避坑科普（10秒短视频）",
            "compliance": "无型号、无地域年限句（人设用'干了大半辈子复印机维修'）；画面用真实复印机实拍B-roll，无型号特写",
            "voice": "edge-tts 云希 zh-CN-YunxiNeural rate+5%",
            "source": "video-publish-agent/output/agnes/agnes_video_1787204710.mp4",
        },
    }
    pack_path = os.path.join(PACKS, f"{TOPIC}-投放包.json")
    with open(pack_path, "w", encoding="utf-8") as f:
        json.dump(pack, f, ensure_ascii=False, indent=2)
    print(f"  投放包: {pack_path}")
    print("\n✅ 生成完成")


if __name__ == "__main__":
    main()
