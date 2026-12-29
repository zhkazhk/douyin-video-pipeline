#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""给佳能 iRC3322L 封面叠加爆款黄字（顶部小黄字标签 + 居中大黄字粗黑描边 + 白字副标题 + 底部品牌）。"""
import os, subprocess, tempfile

from _common import ROOT, find_font

FFMPEG = "ffmpeg"
FONT = find_font()
FONT_REL = "scripts/_covtmp/simhei.ttf"  # 拷贝到项目内，用相对路径避免 filter 里冒号被当分隔符
SRC_DIR = os.path.join(ROOT, "assets", "material", "佳能iRC3322L", "covers")

# 各封面统一文案
LABEL = "办公设备 · 内行严选"
TITLE = "佳能 iRC3322L"
SUBTITLE = "复印机怎么选？内行看这3点"
BRAND = "办公设备严选"

# 不同比例参数 (W,H) -> 各元素 y / fontsize
CFG = {
    "9x16": dict(W=1080, H=1920, scrim_top=640, scrim_bot_y=1620, scrim_bot_h=300,
                 label_y=150, title_y=250, sub_y=430, brand_y=1700,
                 fs_label=46, fs_title=120, fs_sub=54, fs_brand=42, border=12),
    "3x4":  dict(W=1080, H=1440, scrim_top=470, scrim_bot_y=1210, scrim_bot_h=230,
                 label_y=110, title_y=185, sub_y=330, brand_y=1270,
                 fs_label=36, fs_title=92,  fs_sub=42, fs_brand=34, border=10),
}

def write_txt(d, name, text):
    p = os.path.join(d, name + ".txt")
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)
    return p

def dt(textfile, x, y, fs, color, borderw=0, bordercolor="black"):
    s = (f"drawtext=fontfile={FONT_REL}:textfile={textfile}"
         f":x=(w-text_w)/2:y={y}:fontsize={fs}:fontcolor={color}")
    if borderw:
        s += f":borderw={borderw}:bordercolor={bordercolor}"
    return s

def run(cmd):
    print("RUN:", " ".join(cmd[:6]), "...")
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print("STDERR:", r.stderr[-800:])
        raise SystemExit("ffmpeg failed")
    print("  -> done")

def main():
    os.chdir(ROOT)  # 字体以相对路径传给 ffmpeg，需保证 cwd 为仓库根
    td = "scripts/_covtmp"
    os.makedirs(td, exist_ok=True)
    import shutil
    shutil.copyfile(FONT, FONT_REL)
    for img in ["图1", "图3"]:
        for ratio, c in CFG.items():
            inp = os.path.join(SRC_DIR, f"{img}_封面_{ratio}.png")
            out = os.path.join(SRC_DIR, f"{img}_封面_{ratio}_黄字.png")
            if not os.path.exists(inp):
                print("跳过(不存在):", inp); continue
            # 文案文件（用正斜杠路径，避免 Windows 反斜杠被 ffmpeg 当转义）
            f_label = write_txt(td, "label", LABEL).replace("\\", "/")
            f_title = write_txt(td, "title", TITLE).replace("\\", "/")
            f_sub   = write_txt(td, "sub", SUBTITLE).replace("\\", "/")
            f_brand = write_txt(td, "brand", BRAND).replace("\\", "/")
            # 暗色蒙版（保证字看得清）
            scrim = (f"drawbox=x=0:y=0:w={c['W']}:h={c['scrim_top']}:color=black@0.45:t=fill,"
                     f"drawbox=x=0:y={c['scrim_bot_y']}:w={c['W']}:h={c['scrim_bot_h']}:color=black@0.5:t=fill")
            # 文字层
            textf = ",".join([
                dt(f_label, 0, c['label_y'], c['fs_label'], "yellow", borderw=4),
                dt(f_title, 0, c['title_y'], c['fs_title'], "yellow", borderw=c['border']),
                dt(f_sub,   0, c['sub_y'],   c['fs_sub'],   "white"),
                dt(f_brand, 0, c['brand_y'], c['fs_brand'], "white", borderw=3, bordercolor="black"),
            ])
            vf = f"{scrim},{textf}"
            cmd = [FFMPEG, "-y", "-i", inp, "-vf", vf, "-frames:v", "1", out]
            run(cmd)
            print("  写出:", out)

if __name__ == "__main__":
    main()
