#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
「复印机的3个坑」成片生成器
------------------------------------------------------------
完全自产画面：用 PIL 生成封面 + 3 张"坑"卡片（深灰背景 + 黄字大字报），
不依赖任何设备实拍素材 → 零型号露出风险。
配音：edge-tts 云希 zh-CN-YunxiNeural rate+5%（与全号一致）。
拼接：封面首帧 0.5s + 开场白 + 3 坑，xfade 交叉淡入。

内容红线（已证实）：标题/封面/正文永不出现具体型号；
地域年限人设句禁用具体地名/年数 → 人设用"干了大半辈子复印机维修"。

用法：C:/Python314/python.exe scripts/gen_pitfalls.py
"""
import os, subprocess, asyncio, json, shutil

# 自动以脚本所在目录的上级作为项目根目录（脚本放在 <project>/scripts/ 下）
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FFMPEG = "ffmpeg"
FFPROBE = "ffprobe"
FONT = "C:/Windows/Fonts/simhei.ttf"
SAMPLES = os.path.join(ROOT, "video-publish-agent", "samples")
PACKS = os.path.join(ROOT, "video-publish-agent", "publish-packs")
TOPIC = "复印机的3个坑"          # ← 改成当前主题
WORK = os.path.join(ROOT, "assets/material", TOPIC)
os.makedirs(WORK, exist_ok=True)
os.makedirs(SAMPLES, exist_ok=True)
os.makedirs(PACKS, exist_ok=True)

# 不设置代理，避免走已关闭的 7897 死代理导致 TTS 失败
for k in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
    os.environ.pop(k, None)

# ---------- 文案（严守红线）----------
COVER = dict(label="办公设备 · 内行严选", big="复印机的3个坑", sub="新手一踩一个准")
SEG0_VO = "干了大半辈子复印机维修，今天说点实在的：买复印机，这3个坑，新手一踩一个准。"

PITS = [
    dict(
        idx=1, big="只看机器价",
        vo="第一坑，光看机器便宜。硒鼓、碳粉、定影器都是消耗品，一个月打几千张，耗材钱比机器本身还贵。买之前，一定问清单张成本。",
        lines=["硒鼓碳粉定影器都是消耗品", "月打几千张", "耗材比机器还贵", "买前问清单张成本"],
    ),
    dict(
        idx=2, big="乱加碳粉",
        vo="第二坑，碳粉随便加。碳粉不是通用的，选错碳粉、漏粉烧坏显影仓，机器直接报废。加粉之前，先对清楚机器再选粉。",
        lines=["碳粉不是通用的", "选错碳粉会漏粉", "烧坏显影仓直接报废", "加粉先对机器"],
    ),
    dict(
        idx=3, big="急着换耗材",
        vo="第三坑，提示更换就慌。机器显示墨粉不足、该换鼓了，先别急着掏钱。很多时候是计数到期，或者废粉仓满了，清一下、重置一下，还能打很久。",
        lines=["提示更换先别慌", "多是计数到期", "或废粉仓满了", "清一下还能打很久"],
    ),
]

BRAND = "办公设备严选"
TITLE = "复印机的3个坑，新手一踩一个准"
BODY = ("干了大半辈子复印机维修，今天说点实在的。买复印机，这3个坑新手一踩一个准：\n"
        "1️⃣ 别光看机器便宜，耗材才是大头，月打几千张，粉和鼓比机器还贵\n"
        "2️⃣ 碳粉不是通用的，选错碳粉漏粉烧坏显影仓，机器直接报废\n"
        "3️⃣ 提示更换耗材先别急，很多是计数到期或废粉仓满，清一下还能打很久\n"
        "你踩过哪个坑？评论区聊聊。\n"
        "#办公设备 #复印机 #避坑 #维修师傅")
TAGS = ["办公设备", "复印机", "避坑", "维修师傅"]


# ---------- 工具 ----------
def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print("STDERR:", r.stderr[-1500:])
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


# ---------- PIL 卡片 ----------
from PIL import Image, ImageDraw, ImageFont

def load_font(size):
    try:
        return ImageFont.truetype(FONT, size)
    except Exception:
        return ImageFont.load_default()


def _wrap(text, font, max_w, d):
    lines = []
    for para in text.split("\n"):
        cur = ""
        for ch in para:
            if d.textlength(cur + ch, font=font) > max_w and cur:
                lines.append(cur)
                cur = ch
            else:
                cur += ch
        lines.append(cur)
    return lines


def draw_center(d, text, pos, font, color):
    x, y = pos
    bbox = d.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    d.text((x - tw // 2, y - th // 2), text, font=font, fill=color)
    return y + th // 2


def draw_card(path, label, big, sub=None, idx=None, lines=None):
    W, H = 1080, 1920
    img = Image.new("RGB", (W, H), (24, 24, 28))
    d = ImageDraw.Draw(img)
    # 顶部 / 底部 暗带
    d.rectangle([0, 0, W, 300], fill=(0, 0, 0))
    d.rectangle([0, H - 170, W, H], fill=(0, 0, 0))
    # 顶部小黄字标签
    f_lbl = load_font(46)
    draw_center(d, label, (W // 2, 150), f_lbl, (255, 214, 0))

    if idx is None:
        # 封面 / 开场：大标题
        f_big = load_font(108)
        draw_center(d, big, (W // 2, 520), f_big, (255, 214, 0))
        if sub:
            f_sub = load_font(58)
            draw_center(d, sub, (W // 2, 690), f_sub, (255, 255, 255))
    else:
        # 序号圆圈
        cy = 540
        r = 105
        d.ellipse([W // 2 - r, cy - r, W // 2 + r, cy + r], outline=(255, 214, 0), width=10)
        f_num = load_font(140)
        draw_center(d, str(idx), (W // 2, cy), f_num, (255, 214, 0))
        # 标题
        f_big = load_font(76)
        y = draw_center(d, big, (W // 2, 760), f_big, (255, 255, 255))
        if lines:
            f_body = load_font(46)
            y = 960
            for ln in _wrap("  ".join(lines), f_body, W - 200, d):
                y = draw_center(d, ln, (W // 2, y), f_body, (225, 225, 225))
                y += 64

    # 底部品牌
    f_brand = load_font(42)
    draw_center(d, BRAND, (W // 2, H - 92), f_brand, (255, 255, 255))
    img.save(path)


def make_full_clip(img, dur, out):
    run([FFMPEG, "-y", "-loop", "1", "-t", f"{dur:.3f}", "-i", img,
         "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,format=yuv420p",
         "-r", "24", "-c:v", "libx264", "-preset", "fast", "-crf", "23",
         "-pix_fmt", "yuv420p", "-movflags", "+faststart", out])


def burn_cover(body_video, cover_png, out_final):
    run([FFMPEG, "-y", "-i", body_video, "-loop", "1", "-t", "0.5", "-i", cover_png,
         "-filter_complex",
         "[0:v]fps=24[mainv];[0:a]anull[maina];"
         "[1:v]scale=1080:1920:force_original_aspect_ratio=decrease,"
         "pad=1080:1920:(ow-iw)/2:(oh-ih)/2:black,format=yuv420p,setsar=1,fps=24[coverv];"
         "[coverv][mainv]concat=n=2:v=1:a=0[catv];"
         "[catv][maina]concat=n=1:v=1:a=1[outv]",
         "-map", "[outv]", "-c:v", "libx264", "-preset", "fast", "-crf", "22",
         "-c:a", "aac", "-b:a", "192k", out_final])


def build(clips, audios, out_body):
    x = 0.4
    offsets = []
    durs = [probe_dur(c) for c in clips]
    acc = 0.0
    for k in range(1, len(clips)):
        acc = sum(durs[:k]) - k * x
        offsets.append(acc)
    fc = f"[0:v][1:v]xfade=transition=fade:duration={x}:offset={offsets[0]:.3f}[v01];"
    prev = "v01"
    for k in range(2, len(clips)):
        fc += f"[{prev}][{k}:v]xfade=transition=fade:duration={x}:offset={offsets[k-1]:.3f}[v{k:02d}];"
        prev = f"v{k:02d}"
    fc = fc.rstrip(";")
    total = sum(durs) - (len(clips) - 1) * x
    silent = os.path.join(WORK, "_silent.mp4")
    inputs = []
    for c in clips:
        inputs += ["-i", c]
    run([FFMPEG, "-y", *inputs, "-filter_complex", fc,
         "-map", f"[{prev}]", "-t", f"{total:.3f}",
         "-c:v", "libx264", "-preset", "fast", "-crf", "23",
         "-pix_fmt", "yuv420p", "-movflags", "+faststart", silent])
    listing = os.path.join(WORK, "_audiolist.txt")
    with open(listing, "w", encoding="utf-8") as fh:
        for a in audios:
            fh.write(f"file '{a.replace(chr(92), '/')}'\n")
    full = os.path.join(WORK, "_full.mp3")
    run([FFMPEG, "-y", "-f", "concat", "-safe", "0", "-i", listing,
         "-c:a", "libmp3lame", "-b:a", "192k", full])
    run([FFMPEG, "-y", "-i", silent, "-i", full,
         "-map", "0:v:0", "-map", "1:a:0",
         "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", out_body])
    return probe_dur(out_body)


def main():
    print("═══ 生成「复印机的3个坑」═══")
    cover_png = os.path.join(WORK, "封面.png")
    draw_card(cover_png, COVER["label"], COVER["big"], sub=COVER["sub"])

    clips, audios = [], []
    # seg0 开场白（复用封面卡画面 + 开场白配音）
    a0 = os.path.join(WORK, "_seg0_vo.mp3")
    tts(SEG0_VO, a0)
    d0 = probe_dur(a0)
    c0 = os.path.join(WORK, "_seg0.mp4")
    make_full_clip(cover_png, d0, c0)
    clips.append(c0); audios.append(a0)
    print(f"  seg0 开场白: {d0:.2f}s")

    for p in PITS:
        cp = os.path.join(WORK, f"_pit{p['idx']}.png")
        draw_card(cp, COVER["label"], p["big"], idx=p["idx"], lines=p["lines"])
        a = os.path.join(WORK, f"_pit{p['idx']}_vo.mp3")
        tts(p["vo"], a)
        d = probe_dur(a)
        c = os.path.join(WORK, f"_pit{p['idx']}.mp4")
        make_full_clip(cp, d, c)
        clips.append(c); audios.append(a)
        print(f"  坑{p['idx']} {p['big']}: {d:.2f}s")

    body = os.path.join(WORK, "_body_final.mp4")
    bdur = build(clips, audios, body)
    print(f"  body 时长: {bdur:.2f}s")

    final = os.path.join(SAMPLES, "复印机的3个坑.mp4")
    burn_cover(body, cover_png, final)
    fdur = probe_dur(final)
    print(f"  成片: {final}  时长≈{fdur:.2f}s")

    pack = {
        "video": {"file": "复印机的3个坑.mp4", "name": "复印机的3个坑"},
        "posts": [{
            "platform": "douyin",
            "title": TITLE,
            "candidates": [TITLE],
            "body": BODY,
            "tags": TAGS,
        }],
        "_meta": {
            "type": "避坑科普",
            "compliance": "无型号、无地域年限句（人设用'干了大半辈子复印机维修'），画面全自产零型号露出",
            "voice": "edge-tts 云希 zh-CN-YunxiNeural rate+5%",
        },
    }
    pack_path = os.path.join(PACKS, "复印机的3个坑-投放包.json")
    with open(pack_path, "w", encoding="utf-8") as f:
        json.dump(pack, f, ensure_ascii=False, indent=2)
    print(f"  投放包: {pack_path}")
    print("\n✅ 生成完成")


if __name__ == "__main__":
    main()
