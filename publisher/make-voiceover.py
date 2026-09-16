"""生成云希配音（"小帅"声线近似）：分段合成 + 自动重试 + 拼接。
声线: edge-tts zh-CN-YunxiNeural, rate +5%
用法:
  python make-voiceover.py <输出mp3> <句子1>|<句子2>|...
示例:
  python make-voiceover.py assets/voice/内容9.mp3 "操作员不会告诉你的事|触屏这5个按钮你点错3个=卡纸预警|..."
"""
import asyncio, edge_tts, os, subprocess, sys, time

VOICE = 'zh-CN-YunxiNeural'
RATE = '+5%'
MAX_RETRY = 5

async def synth_one(text, out):
    tts = edge_tts.Communicate(text, VOICE, rate=RATE)
    await tts.save(out)

def gen_with_retry(idx, text, out):
    for attempt in range(1, MAX_RETRY + 1):
        try:
            asyncio.run(synth_one(text, out))
            if os.path.getsize(out) > 0:
                print(f'  seg{idx} ✓ ({attempt}次)')
                return True
        except Exception:
            pass
        wait = 1.5 * attempt
        print(f'  seg{idx} 失败, {wait:.0f}s后重试 ({attempt}/{MAX_RETRY})…')
        time.sleep(wait)
    print(f'  seg{idx} ✗ 放弃')
    return False

def concat_mp3(parts, out):
    """ffmpeg concat 拼接 mp3"""
    list_file = os.path.join(os.path.dirname(out), 'tmp_concat.txt')
    with open(list_file, 'w', encoding='utf-8') as f:
        for p in parts:
            f.write(f"file '{p.replace(chr(92), '/')}'\n")
    cmd = ['ffmpeg', '-y', '-v', 'error', '-f', 'concat', '-safe', '0',
           '-i', list_file, '-c', 'copy', out]
    r = subprocess.run(cmd, capture_output=True, text=True)
    try:
        os.remove(list_file)
    except OSError:
        pass
    return r.returncode == 0

def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    out = sys.argv[1]
    sentences = [s.strip() for s in sys.argv[2].split('|') if s.strip()]
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)

    tmpdir = os.path.join(os.path.dirname(os.path.abspath(out)), 'tmp_segs')
    os.makedirs(tmpdir, exist_ok=True)

    parts = []
    ok = 0
    for i, s in enumerate(sentences):
        seg = os.path.join(tmpdir, f'seg_{i}.mp3')
        if gen_with_retry(i, s, seg):
            parts.append(seg)
            ok += 1
        # 请求间隔，降低限流概率
        time.sleep(0.8)

    if not parts:
        print('✗ 全部失败')
        sys.exit(1)

    print(f'拼接 {ok}/{len(sentences)} 段…')
    if concat_mp3(parts, out):
        d = os.path.getsize(out)
        print(f'✓ {out} ({d//1024}KB)')
    else:
        print('✗ 拼接失败')

    for p in parts:
        try: os.remove(p)
        except: pass
    try: os.rmdir(tmpdir)
    except: pass

if __name__ == '__main__':
    main()
