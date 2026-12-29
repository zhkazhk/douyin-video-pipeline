#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
佳能视频限流「三臂隔离测试」素材生成器
------------------------------------------------------------
目的：隔离两个可疑限流因素
  - 因素 A：文案/封面出现具体型号「佳能 iRC3322L」
  - 因素 B：正文出现「我在上海徐汇修复印机20多年」地域+年限句

设计：三臂共用完全相同的 B-roll 画面与 seg1~3 配音，
      仅按臂改变 封面大字 / seg0 配音 / 标题 / 正文 / 标签。
      - arm1 基线：无型号、无地域句
      - arm2 仅型号：有型号、无地域句
      - arm3 仅地域句：无型号、有地域句

输出：
  samples/隔离测试_armN_*.mp4        (封面0.5s + body)
  publish-packs/隔离测试_armN_*-投放包.json
"""
import os, subprocess, asyncio, shutil, json

from _common import ROOT, SAMPLES, PACKS, find_font

BASE = os.path.join(ROOT, "assets", "material", "佳能iRC3322L")
FFMPEG = "ffmpeg"
FFPROBE = "ffprobe"
FONT = find_font()
FONT_REL = "scripts/_covtmp/simhei.ttf"
WORK = os.path.join(BASE, "隔离测试")
os.makedirs(WORK, exist_ok=True)

# 若所在网络访问 edge-tts 需要代理，请自行设置 HTTPS_PROXY 环境变量


def _first_mp4(folder):
    """取目录下第一个 mp4；目录不存在时返回 None（不在此处报错，真正用到时再提示）。"""
    try:
        names = sorted(n for n in os.listdir(folder) if n.endswith(".mp4"))
    except FileNotFoundError:
        return None
    return os.path.join(folder, names[0]) if names else None


AGNES = _first_mp4(os.path.join(BASE, "agnes"))
IMG1 = os.path.join(BASE, "图1_整机外观.png")
IMG2 = os.path.join(BASE, "图2_红头专色.png")
IMG3 = os.path.join(BASE, "图3_参数汇总.png")
COVER_BG = os.path.join(BASE, "covers", "图1_封面_9x16.png")

# 三臂定义（仅变量不同，其余一致）
ARMS = {
    "arm1_基线": dict(
        cover_title="办公复印机",
        seg0="办公室换复印机，认准这台就够了。",
        title="复印机怎么选？内行看这3点",
        body="办公室换复印机，别只看价格，内行都盯这3点： "
             "1️⃣ A3、A4 通吃，一台顶两台 "
             "2️⃣ 红头专色复印，公章红头不偏色 "
             "3️⃣ 22页/分钟，Wi-Fi 和 U 盘直打 "
             "你单位用哪款？评论区聊聊。 "
             "#办公设备 #打印机选购 #办公技巧",
        has_model=False, has_loc=False,
    ),
    "arm2_仅型号": dict(
        cover_title="佳能 iRC3322L",
        seg0="办公室换复印机，认准这台佳能 iRC3322L。",
        title="复印机怎么选？内行看这3点，佳能iRC3322L全中",
        body="办公室换复印机，别只看价格，内行都盯这3点： "
             "1️⃣ A3、A4 通吃，一台顶两台 "
             "2️⃣ 红头专色复印，公章红头不偏色 "
             "3️⃣ 22页/分钟，Wi-Fi 和 U 盘直打 "
             "这台佳能 iRC3322L 刚好全中。你单位用哪款？评论区聊聊。 "
             "#佳能复印机 #办公设备 #打印机选购 #办公技巧",
        has_model=True, has_loc=False,
    ),
    "arm3_仅地域": dict(
        cover_title="办公复印机",
        seg0="办公室换复印机，认准这台就够了。",
        title="复印机怎么选？内行看这3点",
        body="我在上海徐汇修复印机20多年，今天说点实在的。"
             "办公室换复印机，别只看价格，内行都盯这3点： "
             "1️⃣ A3、A4 通吃，一台顶两台 "
             "2️⃣ 红头专色复印，公章红头不偏色 "
             "3️⃣ 22页/分钟，Wi-Fi 和 U 盘直打 "
             "你单位用哪款？评论区聊聊。 "
             "#办公设备 #打印机选购 #办公技巧",
        has_model=False, has_loc=True,
    ),
}

# 三臂共用的 seg1~3 配音（与原始成片一致，不随臂变化）
SHARED_SEGS = [
    (IMG1, "A3、A4 都能打，一台顶两台。"),
    (IMG2, "更关键的是红头专色复印，公章红头不偏色、不走样。"),
    (IMG3, "每分钟 22 页，还带 Wi-Fi 和 U 盘直打，小办公室的性价比之选。"),
]

# 封面统一元素
LABEL = "办公设备 · 内行严选"
SUBTITLE = "复印机怎么选？内行看这3点"
BRAND = "办公设备严选"

# 9x16 封面参数
C9 = dict(W=1080, H=1920, scrim_top=640, scrim_bot_y=1620, scrim_bot_h=300,
          label_y=150, title_y=250, sub_y=430, brand_y=1700,
          fs_label=46, fs_title=120, fs_sub=54, fs_brand=42, border=12)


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


def write_txt(d, name, text):
    p = os.path.join(d, name + ".txt")
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)
    return p.replace("\\", "/")


def make_cover(title_text, out_png):
    # 注意：drawtext 的 fontfile/textfile 值绝不能含冒号（C:/ 的 ":" 会被当滤镜分隔符），
    # 必须用相对路径（相对 CWD=项目根），与原 gen_cover_text.py 一致。
    td = "scripts/_covtmp"
    os.makedirs(td, exist_ok=True)
    fr = "scripts/_covtmp/simhei.ttf"
    shutil.copyfile(FONT, fr)
    f_label = write_txt(td, "label", LABEL)
    f_title = write_txt(td, "title", title_text)
    f_sub = write_txt(td, "sub", SUBTITLE)
    f_brand = write_txt(td, "brand", BRAND)
    def dt(textfile, y, fs, color, borderw=0, bordercolor="black"):
        return (f"drawtext=fontfile={fr}:textfile={textfile}"
                f":x=(w-text_w)/2:y={y}:fontsize={fs}:fontcolor={color}"
                + (f":borderw={borderw}:bordercolor={bordercolor}" if borderw else ""))
    scrim = (f"drawbox=x=0:y=0:w={C9['W']}:h={C9['scrim_top']}:color=black@0.45:t=fill,"
             f"drawbox=x=0:y={C9['scrim_bot_y']}:w={C9['W']}:h={C9['scrim_bot_h']}:color=black@0.5:t=fill")
    textf = ",".join([
        dt(f_label, C9['label_y'], C9['fs_label'], "yellow", borderw=4),
        dt(f_title, C9['title_y'], C9['fs_title'], "yellow", borderw=C9['border']),
        dt(f_sub,   C9['sub_y'],   C9['fs_sub'],   "white"),
        dt(f_brand, C9['brand_y'], C9['fs_brand'], "white", borderw=3, bordercolor="black"),
    ])
    cmd = [FFMPEG, "-y", "-i", COVER_BG, "-vf", f"{scrim},{textf}",
           "-frames:v", "1", out_png]
    run(cmd)


def make_img_clip(img, d, out):
    run([FFMPEG, "-y", "-loop", "1", "-t", f"{d:.3f}", "-i", img,
         "-filter_complex",
         "[0:v]split=2[bg][fg];"
         "[bg]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
         "gblur=sigma=45,format=yuv420p[bgb];"
         "[fg]scale=900:-1:flags=lanczos[fgc];"
         "[bgb][fgc]overlay=(W-w)/2:(H-h)/2[v0]",
         "-map", "[v0]", "-t", f"{d:.3f}", "-r", "24",
         "-c:v", "libx264", "-preset", "fast", "-crf", "23",
         "-pix_fmt", "yuv420p", "-movflags", "+faststart", out])


def make_agnes_clip(mp4, d, out):
    run([FFMPEG, "-y", "-i", mp4, "-t", f"{d:.3f}",
         "-filter_complex",
         "[0:v]split=2[bg][fg];"
         "[bg]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
         "gblur=sigma=45,format=yuv420p[bgb];"
         "[fg]scale=980:980:force_original_aspect_ratio=decrease[fgc];"
         "[bgb][fgc]overlay=(W-w)/2:(H-h)/2[v0]",
         "-map", "[v0]", "-t", f"{d:.3f}", "-r", "24",
         "-c:v", "libx264", "-preset", "fast", "-crf", "23",
         "-pix_fmt", "yuv420p", "-movflags", "+faststart", out])


def build_body(seg0_text, out_body):
    """拼 body 视频（封面外的正片）：agnes + 图1/2/3，各配云希解说。返回时长。"""
    clips, durs, audios = [], [], []
    # seg0：agnes 开场
    a0 = os.path.join(WORK, "_seg0_vo.mp3"); tts(seg0_text, a0)
    d0 = min(probe_dur(a0), 6.0); durs.append(d0)
    c0 = os.path.join(WORK, "_seg0.mp4"); make_agnes_clip(AGNES, d0, c0)
    clips.append(c0); audios.append(a0); print(f"  seg0: {d0:.2f}s")
    # seg1~3 共用
    for i, (src, text) in enumerate(SHARED_SEGS, start=1):
        a = os.path.join(WORK, f"_seg{i}_vo.mp3"); tts(text, a)
        d = probe_dur(a); durs.append(d)
        c = os.path.join(WORK, f"_seg{i}.mp4")
        make_img_clip(src, d, c)
        clips.append(c); audios.append(a); print(f"  seg{i}: {d:.2f}s")

    x = 0.4
    offsets = []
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


def main():
    missing = [p for p in (AGNES, IMG1, IMG2, IMG3, COVER_BG) if not (p and os.path.exists(p))]
    if missing:
        raise SystemExit(
            "缺少素材（本脚本复用既有 B-roll / 封面）：\n  "
            + "\n  ".join(str(m) for m in missing)
            + f"\n请把 AI 开场视频放 {os.path.join(BASE, 'agnes')}，"
              f"三张产品图与封面放 {BASE} 后重试。"
        )
    for arm, cfg in ARMS.items():
        print(f"\n════ 生成 {arm} ════")
        cover_png = os.path.join(WORK, f"{arm}_封面.png")
        make_cover(cfg["cover_title"], cover_png)
        body = os.path.join(WORK, f"{arm}_body.mp4")
        bdur = build_body(cfg["seg0"], body)
        final = os.path.join(SAMPLES, f"隔离测试_{arm}.mp4")
        burn_cover(body, cover_png, final)
        fdur = probe_dur(final)
        print(f"  成片: {final}  时长≈{fdur:.2f}s")

        # 投放包
        pack = {
            "video": {"file": f"隔离测试_{arm}.mp4", "name": f"隔离测试{arm}"},
            "posts": [{
                "platform": "douyin",
                "title": cfg["title"],
                "candidates": [cfg["title"]],
                "body": cfg["body"],
                "tags": ["办公设备", "打印机选购", "办公技巧"],
            }],
            "_meta": {
                "arm": arm,
                "has_model": cfg["has_model"],
                "has_location": cfg["has_loc"],
                "note": "三臂隔离测试素材，B-roll 画面与 seg1~3 配音三臂一致，仅变量不同",
            },
        }
        pack_path = os.path.join(PACKS, f"隔离测试_{arm}-投放包.json")
        with open(pack_path, "w", encoding="utf-8") as f:
            json.dump(pack, f, ensure_ascii=False, indent=2)
        print(f"  投放包: {pack_path}")

    print("\n✅ 三臂素材全部生成完成")
    print("发布命令（建议同日间隔数小时发，避免系统性限流）：")
    for arm in ARMS:
        print(f'  node scripts/douyin-upload4.js 隔离测试_{arm}.mp4')


if __name__ == "__main__":
    main()
