---
name: douyin-card-video-generator
description: Generate Douyin/TikTok talking-head style videos with self-produced
  text-card frames (no real-device footage), using PIL for 1080x1920
  cover/pitfall cards, edge-tts Yunxi voiceover, and ffmpeg xfade assembly. Use
  when the user wants to create "X things you must avoid" / "N secrets" / "N
  truths" style short videos without risking OCR detection of specific model
  numbers or location/tenure claims.
agent_created: true
disable: true
---

# Douyin Card Video Generator

This skill produces a 15–50 second vertical video (1080×1920) for Douyin from a simple text outline. It is designed for content that must avoid specific model names, brand names, and location/tenure claims — proven triggers for ≈0-view suppression on Douyin.

## When to use

- The user wants a video like “复印机的3个坑”, “墨盒的3个真相”, “维修师傅不会告诉你的3个秘密”.
- No suitable device footage is available, or existing footage shows specific model numbers/logos that could trigger OCR-based limiting.
- The account has already shown that specific model names or “我在XX修机XX年” phrasing suppress traffic.

## What it produces

- `video-publish-agent/samples/<topic>.mp4` — final video with cover burned into the first 0.5s.
- `video-publish-agent/publish-packs/<topic>-投放包.json` — upload package for `douyin-upload4.js`.
- `assets/material/<topic>/封面.png` — static cover image.

## Workflow

1. **Copy the template script** into the target project:
   - Source: `~/.workbuddy/skills/douyin-card-video-generator/scripts/gen_pitfalls_template.py`
   - Target: `<project>/scripts/gen_<topic>.py`
2. **Edit the script**:
   - Change `TOPIC` to a short folder-safe name (e.g., `墨盒的3个真相`).
   - Change `COVER["big"]`, `COVER["sub"]`, `SEG0_VO`, and the `PITS` list (3 items recommended).
   - Keep all wording free of **specific model numbers**, **brand names**, and **location/tenure claims** like “我在上海徐汇修复印机20多年”. Use softened experience phrasing such as “干了大半辈子复印机维修”.
   - Adjust `TITLE` and `BODY` to match.
   - Make sure `TAGS` are 3–4 relevant hashtags (without #, the script appends them).
3. **Run the generator**:
   ```bash
   C:/Python314/python.exe scripts/gen_<topic>.py
   ```
   - Requires Python 3.14+ with `Pillow` and `edge_tts` installed.
   - `ffmpeg` and `ffprobe` must be on PATH.
   - The script clears `HTTP_PROXY`/`HTTPS_PROXY` to avoid sending TTS requests through a dead local proxy.
4. **Validate compliance** before publishing:
   - Search title/body for: `佳能`, `上海`, `徐汇`, `iRC`, `型号`, `20多年`, `柯美`, `惠普`, `富士`, etc.
   - Check the first frame of the output video is the intended yellow-title cover.
5. **Publish**:
   ```bash
   cd video-publish-agent
   NODE_OPTIONS= NODE_PATH=C:/Users/CCL/.workbuddy/binaries/node/workspace/node_modules \
   C:/Users/CCL/.workbuddy/binaries/node/versions/22.12.0/node.exe scripts/douyin-upload4.js <topic>.mp4
   ```
   - The upload script reads `<project>/video-publish-agent/publish-packs/<topic>-投放包.json`.

## Technical notes

- **Cover**: PIL draws a 1080×1920 card with top yellow label, large centered title, subtitle, and bottom brand. This frame is burned to the video’s first 0.5s so Douyin uses it as the cover.
- **Body cards**: One PIL card per segment (intro + 3 pits). Each card is looped for the duration of its voiceover.
- **Voiceover**: `edge_tts.Communicate(..., "zh-CN-YunxiNeural", rate="+5%")` with 3 retries.
- **Assembly**: `ffmpeg` xfade transitions (0.4s fade) between segments; audio tracks are concatenated with `ffmpeg concat`.

## 10-second real-device B-roll variant

If you have clean 10s device footage (no readable model numbers/logos in close-up), use `scripts/gen_pitfalls_10s_template.py` instead. It does **not** use PIL cards; it uses the provided video as the full background, burns a persistent yellow title + 3 timed captions, replaces the original audio with a Yunxi voiceover, and pads the audio to exactly 10 seconds.

Workflow differences:
1. Copy `scripts/gen_pitfalls_10s_template.py` into the project as `scripts/gen_<topic>_10s.py`.
2. Set `TOPIC`, `SRC_VIDEO` (path to your 10s footage), and all text constants.
3. Tune `CAPTIONS` time segments to match the voiceover pacing.
4. Run with system Python 3.14+ (uses `drawtext` with a relative font path; no Pillow required).

Caveat: Real footage may contain brand badges in wide shots. That is usually safe if model numbers are unreadable and the title/body never mention brand+model, but use with the same caution as any device footage.

## Known pitfalls

- **Pillow install on managed Python 3.13.12 may fail**: In this environment, `pip install Pillow` consistently breaks at ~338KB due to network egress. Prefer system Python 3.14+ if it already has Pillow. The 10s variant does not need Pillow.
- **Do not let fontfile/textfile paths contain colons** when using ffmpeg `drawtext`; the 10s template uses a copied simhei.ttf under the assets folder and references it with a relative path.
- **Cover must be burned to video**: Douyin Web uploader does not allow custom cover upload. The PIL-card variant burns a 0.5s cover; the 10s real-footage variant uses the first frame (title overlay on footage) as the cover.
- **Body length**: Aim for 20–35s for best completion rate. If the script output exceeds ~50s, trim pit descriptions or split fewer points per video. For the 10s variant, keep voiceover under 10 seconds and captions to 3 short points.
