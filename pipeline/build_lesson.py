"""content/LNN.json → 幻灯片 PNG、配音、整课 mp4、中英 vtt、网站数据 build/site/data/LNN.js。

用法：python build_lesson.py L01 [--check]   （--check 只校验 + 渲染幻灯片，不合成配音和视频）
中间产物缓存在 build/cache/，按内容哈希命名，改一句只重做那一句。
"""
import asyncio, hashlib, json, os, subprocess, sys, wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / 'build/cache'
SITE = ROOT / 'build/site'
VOICE, RATE = 'zh-CN-XiaoxiaoNeural', '+0%'
SR = 24000
LEAD, GAP, SCENE_GAP, TAIL = 0.4, 0.35, 0.6, 1.5
COURSE = '食品标准与法规'


def h(*parts):
    return hashlib.sha1('\x1f'.join(map(str, parts)).encode()).hexdigest()[:16]


# ---------------- 校验 ----------------
def validate(L):
    errs = []
    names = [s['name'] for s in L['scenes']]
    if len(set(names)) != len(names): errs.append('场景名重复')
    covered = [n for sec in L['sections'] for n in sec['scenes']]
    if covered != names: errs.append(f'sections 未按顺序不重不漏覆盖场景：缺 {set(names) - set(covered)} 多 {set(covered) - set(names)}')
    for s in L['scenes']:
        if not s.get('beats'): errs.append(f'{s["name"]} 无 beats')
        for b in s.get('beats', []):
            if not b.get('say'): errs.append(f'{s["name"]} 有空 beat')
            for x in b.get('say', []):
                if not x.get('zh') or not x.get('en'): errs.append(f'{s["name"]} 有句子缺 zh/en')
            if b['slide'].get('type') == 'image' and not (ROOT / 'source/media' / L['id'] / b['slide']['img']).exists():
                errs.append(f'{s["name"]} 图片不存在 {b["slide"]["img"]}')
    checks = [sec['check'] for sec in L['sections'] if sec.get('check')] + L.get('quiz', [])
    for c in checks:
        if not (0 <= c['answer'] < len(c['options'])): errs.append(f'答案下标越界：{c["q"]}')
    for sec in L['sections']:
        for d in sec.get('demos', []):
            if d not in L.get('demos', {}): errs.append(f'未定义 demo {d}')
        for l in sec.get('laws', []):
            for k in ('old', 'now', 'date', 'status'):
                if k not in l: errs.append(f'laws 缺 {k}：{l.get("now")}')
    for d in L.get('demos', {}).values():
        if d['type'] == 'case':
            for nid, n in d['nodes'].items():
                for c in n.get('choices', []):
                    if c['to'] not in d['nodes']: errs.append(f'case {d["title"]} 节点 {nid} 指向不存在的 {c["to"]}')
    return errs


# ---------------- 幻灯片 ----------------
def render_slides(L):
    ctx = {'kicker': f'{COURSE} · {L["chapter"]} · {L["id"]}', 'media': (ROOT / 'source/media' / L['id']).as_uri()}
    jobs, outs = [], []
    for s in L['scenes']:
        for b in s['beats']:
            out = CACHE / 'slides' / f'{h(json.dumps(b["slide"], sort_keys=True, ensure_ascii=False), ctx["kicker"], (ROOT / "pipeline/slide.html").stat().st_mtime)}.png'
            b['_png'] = out; outs.append(out)
            if not out.exists(): jobs.append({'slide': b['slide'], 'ctx': ctx, 'out': str(out)})
    (CACHE / 'slides').mkdir(parents=True, exist_ok=True)
    if jobs:
        jf = CACHE / f'jobs-{L["id"]}.json'; jf.write_text(json.dumps(jobs, ensure_ascii=False))
        r = subprocess.run(['node', str(ROOT / 'pipeline/render_slides.mjs'), str(jf)], capture_output=True, text=True, check=True)
        over = json.loads(r.stdout.strip().splitlines()[-1])
        if over:
            bad = {o['out']: o['overflow'] for o in over}
            msgs = []
            for s in L['scenes']:
                for b in s['beats']:
                    if str(b['_png']) in bad:
                        msgs.append(f'  {s["name"]} [{b["slide"]["type"]}] {b["slide"].get("title")} 溢出 {bad[str(b["_png"])]}px')
                        b['_png'].unlink(missing_ok=True)
            raise SystemExit('幻灯片内容溢出，请删字：\n' + '\n'.join(msgs))
    return outs


# ---------------- 配音 ----------------
import re
DIG = dict(zip('0123456789', '零一二三四五六七八九'))
STD = re.compile(r'\b(GB/T|GB/Z|GB|NY/T|NY|SN/T|SN|WS/T|WS|QB/T|LS/T|SB/T|RB/T|CXS|CXC|CXG)\s*([\d.]+)(?:\s*[—–-]\s*(\d{4}))?')


def spoken(zh):
    """只改朗读用的文本：标准号按位读（GB 2760—2024 → GB 二七六零，二零二四版），字幕保持原样。"""
    def one(m):
        code = m.group(1).replace('/', ' ')
        num = ''.join(DIG.get(c, '点') for c in m.group(2))
        year = f'，{"".join(DIG[c] for c in m.group(3))}版' if m.group(3) else ''
        return f'{code} {num}{year}'
    return STD.sub(one, zh)

async def tts_all(sentences):
    import edge_tts
    sem = asyncio.Semaphore(6)
    async def one(x):
        text = spoken(x['zh'])
        mp3 = CACHE / 'tts' / f'{h(VOICE, RATE, text)}.mp3'
        x['_mp3'] = mp3
        if mp3.exists() and mp3.stat().st_size > 0: return
        async with sem:
            for attempt in range(5):
                try:
                    await edge_tts.Communicate(text, VOICE, rate=RATE).save(str(mp3) + '.part')
                    os.replace(str(mp3) + '.part', mp3); return
                except Exception as e:
                    if attempt == 4: raise RuntimeError(f'TTS 失败：{x["zh"][:30]} {e}')
                    await asyncio.sleep(2 + 3 * attempt)
    (CACHE / 'tts').mkdir(parents=True, exist_ok=True)
    await asyncio.gather(*(one(x) for x in sentences))


def pcm(mp3):
    return subprocess.run(['ffmpeg', '-v', 'error', '-i', str(mp3), '-f', 's16le', '-ac', '1', '-ar', str(SR), '-'],
                          capture_output=True, check=True).stdout


def trim(raw, thr=200):
    """去掉 TTS 首尾静音，句间停顿统一由 GAP 控制。"""
    import array
    a = array.array('h', raw)
    i = next((k for k, v in enumerate(a) if abs(v) > thr), 0)
    j = next((k for k in range(len(a) - 1, -1, -1) if abs(a[k]) > thr), len(a) - 1)
    pad = int(0.05 * SR)
    return a[max(0, i - pad):min(len(a), j + pad)].tobytes()


# ---------------- 主流程 ----------------
def vtt_time(t):
    return f'{int(t // 3600):02d}:{int(t % 3600 // 60):02d}:{t % 60:06.3f}'


def build(lid, check_only=False):
    L = json.loads((ROOT / 'content' / f'{lid}.json').read_text())
    errs = validate(L)
    if errs: raise SystemExit('校验失败：\n  ' + '\n  '.join(errs))
    render_slides(L)
    n_sent = sum(len(b['say']) for s in L['scenes'] for b in s['beats'])
    print(f'{lid} 校验通过，幻灯片已渲染；{len(L["scenes"])} 场景 {n_sent} 句')
    if check_only: return

    sentences = [x for s in L['scenes'] for b in s['beats'] for x in b['say']]
    asyncio.run(tts_all(sentences))

    audio = bytearray(); t = 0.0
    silence = lambda sec: b'\0\0' * int(round(sec * SR))
    frames = []  # (png, start)
    for s in L['scenes']:
        if s is not L['scenes'][0]:
            audio += silence(SCENE_GAP); t += SCENE_GAP
        s['start'] = round(t, 2)
        for b in s['beats']:
            frames.append((b['_png'], t))
            audio += silence(LEAD); t += LEAD
            for x in b['say']:
                raw = trim(pcm(x['_mp3']))
                x['t'] = round(t, 2); audio += raw; t += len(raw) / 2 / SR; x['e'] = round(t, 2)
                audio += silence(GAP); t += GAP
    audio += silence(TAIL); t += TAIL
    duration = round(t, 2)

    work = CACHE / lid; work.mkdir(parents=True, exist_ok=True)
    wav = work / 'audio.wav'
    with wave.open(str(wav), 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(bytes(audio))
    lst = work / 'frames.txt'
    with lst.open('w') as f:
        for i, (png, st) in enumerate(frames):
            end = frames[i + 1][1] if i + 1 < len(frames) else duration
            f.write(f"file '{png}'\nduration {end - st:.3f}\n")
        f.write(f"file '{frames[-1][0]}'\n")

    stem = f'{lid}-{L["chapter"]}-{L["title"]}'
    vdir = SITE / 'videos'; vdir.mkdir(parents=True, exist_ok=True)
    mp4 = vdir / f'{stem}.mp4'
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', str(lst), '-i', str(wav),
                    '-vf', 'fps=10,format=yuv420p', '-c:v', 'libx264', '-tune', 'stillimage', '-crf', '24', '-preset', 'medium',
                    '-g', '20', '-c:a', 'aac', '-b:a', '96k', '-t', f'{duration:.2f}', '-movflags', '+faststart', str(mp4)], check=True)
    for lang in ('zh', 'en'):
        cues = [f'{vtt_time(x["t"])} --> {vtt_time(x["e"])}\n{x[lang]}' for x in sentences]
        (vdir / f'{stem}.{lang}.vtt').write_text('WEBVTT\n\n' + '\n\n'.join(cues) + '\n')

    site = {k: L[k] for k in ('id', 'chapter', 'title', 'track', 'summary', 'tags', 'objectives', 'sections', 'demos', 'quiz', 'exercises', 'authored') if k in L}
    site.update(duration=duration, video=f'videos/{stem}.mp4', zh=f'videos/{stem}.zh.vtt', en=f'videos/{stem}.en.vtt',
                scenes=[{'name': s['name'], 'start': s['start'],
                         'sentences': [{k: x[k] for k in ('t', 'e', 'zh', 'en', 'ask') if k in x} for b in s['beats'] for x in b['say']]}
                        for s in L['scenes']])
    ddir = SITE / 'data'; ddir.mkdir(parents=True, exist_ok=True)
    (ddir / f'{lid}.js').write_text('window.LESSON=' + json.dumps(site, ensure_ascii=False) + ';\n')
    print(f'{lid} 完成：{duration / 60:.1f} 分钟 → {mp4.name}')


if __name__ == '__main__':
    build(sys.argv[1], '--check' in sys.argv)
