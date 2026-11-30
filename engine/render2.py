"""Viralyst engine v2: full-screen B-roll + word-by-word captions + Kokoro voice.
Storyboard (storyboards2/*.json):
{"title":..., "speed":1.1, "scenes":[
  {"say":"...", "clip":"https://...mp4", "start":0, "big":"68 YEARS", "big_color":"yellow",
   "hl":["68","years"], "pause":0.3}
 ], "credits":["Name (Pexels)", ...]}
Usage: python engine/render2.py storyboards2/x.json videos/x.mp4
"""
import json, os, sys, re, math, subprocess, hashlib, tempfile
import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1920, 30
HERE = os.path.dirname(os.path.abspath(__file__))
FONT_CAP = os.path.join(HERE, 'fonts', 'InterDisplay-Black.otf')
FONT_UI = os.path.join(HERE, 'fonts', 'Poppins-Bold.ttf')
YEL = (255, 222, 60); WHITE = (255, 255, 255); PINK = (255, 60, 126); CYAN = (67, 213, 239)
COLORS = {'yellow': YEL, 'white': WHITE, 'pink': PINK, 'cyan': CYAN}
CACHE = os.environ.get('CLIP_CACHE', os.path.join(tempfile.gettempdir(), 'viralyst_clips'))
_f = {}
def font(path, size):
    k = (path, size)
    if k not in _f: _f[k] = ImageFont.truetype(path, size)
    return _f[k]

def fetch(url):
    os.makedirs(CACHE, exist_ok=True)
    p = os.path.join(CACHE, hashlib.md5(url.encode()).hexdigest() + '.mp4')
    if url.startswith('file://'): return url[7:]
    if not os.path.exists(p) or os.path.getsize(p) < 10000:
        subprocess.check_call(['curl', '-sSL', '--retry', '3', '-A', 'Mozilla/5.0 (Viralyst render)', '-o', p, url])
    return p

def voice(scenes, speed, wav, models):
    from kokoro_onnx import Kokoro
    import soundfile as sf
    k = Kokoro(os.path.join(models, 'kokoro-v1.0.onnx'), os.path.join(models, 'voices-v1.0.bin'))
    sr = 24000; parts = []; t = 0.0; out = []
    for sc in scenes:
        s, sr = k.create(sc['say'], voice=sc.get('voice', 'af_jessica'), speed=sc.get('speed', speed), lang='en-us')
        idx = np.where(np.abs(s) > 0.01)[0]; s = s[max(0, idx[0]-300):idx[-1]+600]
        d = len(s)/sr; gap = sc.get('pause', 0.25)
        out.append({'start': t, 'speech': d, 'end': t+d+gap})
        parts += [s, np.zeros(int(gap*sr), dtype=s.dtype)]; t += d+gap
    tail = scenes[-1].get('hold', 1.0); parts.append(np.zeros(int(tail*sr), dtype=parts[0].dtype)); out[-1]['end'] = t+tail
    sf.write(wav, np.concatenate(parts), sr); return out

def word_times(text, start, dur):
    words = text.split()
    weights = [len(re.sub(r'[^\w]', '', w)) + 2 for w in words]
    tot = sum(weights); t = start; res = []
    for w, wt in zip(words, weights):
        d = dur * wt / tot; res.append((w, t, t+d)); t += d
    return res

def chunks(words, maxw=3, maxc=16):
    out, cur = [], []
    for w in words:
        if cur and (len(cur) >= maxw or sum(len(x[0]) for x in cur) + len(w[0]) > maxc or re.search(r'[.,?!:;]$', cur[-1][0])):
            out.append(cur); cur = []
        cur.append(w)
    if cur: out.append(cur)
    return out

def stroke_text(d, xy, s, f, fill, sw=10):
    d.text(xy, s, font=f, fill=fill, stroke_width=sw, stroke_fill=(0, 0, 0))

def caption_layer(chunk, active_i, pop, hl):
    L = Image.new('RGBA', (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(L)
    size = int(104 * (0.86 + 0.14*pop)); f = font(FONT_CAP, size)
    words = [c[0].upper() for c in chunk]
    space = d.textlength(' ', font=f)
    widths = [d.textlength(w, font=f) for w in words]
    total = sum(widths) + space*(len(words)-1)
    while total > W-120 and size > 60:
        size -= 6; f = font(FONT_CAP, size); space = d.textlength(' ', font=f)
        widths = [d.textlength(w, font=f) for w in words]; total = sum(widths)+space*(len(words)-1)
    x = (W-total)/2; y = 1180 - size/2
    for i, w in enumerate(words):
        clean = re.sub(r'[^\w]', '', w).lower()
        col = YEL if (i == active_i or clean in hl) else WHITE
        if i == active_i and clean in hl: col = PINK
        stroke_text(d, (x, y), w, f, col, sw=max(8, size//11))
        x += widths[i] + space
    return L

def big_layer(text, color, pop):
    L = Image.new('RGBA', (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(L)
    lines = text.split('\n'); size = int(130*(0.7+0.3*pop))
    f = font(FONT_CAP, size)
    while max(d.textlength(l, font=f) for l in lines) > W-110 and size > 50:
        size -= 6; f = font(FONT_CAP, size)
    y = 470 - (len(lines)-1)*size*0.55
    for l in lines:
        w = d.textlength(l, font=f); stroke_text(d, ((W-w)/2, y), l, f, COLORS.get(color, YEL), sw=max(8, size//10)); y += size*1.08
    return L

def chrome(img, t, total, show_brand):
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, int(W*t/total), 9], fill=YEL)
    if show_brand:
        f = font(FONT_UI, 34); d.text((48, 52), 'VIRALYST', font=f, fill=(255, 255, 255), stroke_width=4, stroke_fill=(0, 0, 0))

def ease(x): x = min(max(x, 0), 1); return 1-(1-x)**3

def scene_frames(path, start, dur, idx):
    # scale+crop to 9:16 with a slow push-in; alternate zoom direction per scene
    z0, z1 = (1.00, 1.08) if idx % 2 == 0 else (1.08, 1.00)
    n = int(math.ceil(dur*FPS)) + 2
    vf = (f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
          f"scale=w='trunc({W}*({z0}+({z1}-{z0})*n/{n})/2)*2':h=-2:eval=frame,crop={W}:{H},"
          f"eq=brightness=-0.06:saturation=1.08,fps={FPS}")
    cmd = ['ffmpeg', '-loglevel', 'quiet', '-stream_loop', '-1', '-ss', str(start), '-i', path, '-t', f'{dur+0.2:.3f}',
           '-vf', vf, '-an', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-']
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    fs = W*H*3
    while True:
        b = p.stdout.read(fs)
        if len(b) < fs: break
        yield Image.frombuffer('RGB', (W, H), b, 'raw', 'RGB', 0, 1)
    p.wait()

def vignette():
    y = np.linspace(0, 1, H)[:, None]
    a = np.clip((y-0.45)/0.55, 0, 1)**1.3*150 + np.clip((0.22-y)/0.22, 0, 1)*90
    m = np.repeat(a, W, axis=1).astype(np.uint8)
    L = Image.new('RGBA', (W, H), (0, 0, 0, 0)); L.putalpha(Image.fromarray(m)); return L

def render(sb_path, out_mp4):
    sb = json.load(open(sb_path)); scenes = sb['scenes']
    models = os.environ.get('KOKORO_DIR', os.path.join(HERE, '..', 'models'))
    wav = out_mp4[:-4] + '.wav'
    T = voice(scenes, sb.get('speed', 1.1), wav, models); total = T[-1]['end']
    VIG = vignette()
    enc = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
        '-i', wav, '-af', 'loudnorm=I=-14:TP=-1.5', '-c:v', 'libx264', '-preset', 'medium', '-crf', '20', '-pix_fmt', 'yuv420p',
        '-c:a', 'aac', '-b:a', '192k', '-shortest', '-movflags', '+faststart', out_mp4], stdin=subprocess.PIPE)
    frame_no = 0
    for si, sc in enumerate(scenes):
        st, en = T[si]['start'], T[si]['end']
        wts = word_times(sc['say'], st, T[si]['speech'])
        chs = chunks(wts); hl = set(w.lower() for w in sc.get('hl', []))
        path = fetch(sc['clip'])
        target_end = int(round(en*FPS))
        gen = scene_frames(path, sc.get('start', 0), en-st, si)
        last = None
        while frame_no < target_end:
            try: img = next(gen).convert('RGB'); last = img
            except StopIteration: img = last.copy() if last else Image.new('RGB', (W, H))
            t = frame_no/FPS; lt = t-st
            img = img.copy(); img.paste(VIG, (0, 0), VIG)
            # caption chunk
            cur = None
            for c in chs:
                if c[0][1] <= t < c[-1][2] + 0.12: cur = c
            if cur is None and chs and t >= chs[-1][-1][2]: cur = chs[-1]
            if cur:
                ai = max([i for i, w in enumerate(cur) if w[1] <= t] or [0])
                pop = ease((t-cur[0][1])/0.12)
                L = caption_layer(cur, ai, pop, hl); img.paste(L, (0, 0), L)
            if sc.get('big'):
                pop = ease((lt-sc.get('big_at', 0.05))/0.18)
                if lt >= sc.get('big_at', 0.05):
                    L = big_layer(sc['big'], sc.get('big_color', 'yellow'), pop); img.paste(L, (0, 0), L)
            chrome(img, t, total, show_brand=si > 0)
            if si > 0 and lt < 2/FPS:  # cut punch
                img = Image.blend(img, Image.new('RGB', (W, H), (255, 255, 255)), 0.18)
            enc.stdin.write(img.tobytes()); frame_no += 1
        gen.close()
    enc.stdin.close(); enc.wait(); os.remove(wav)
    if enc.returncode: raise SystemExit('encode failed')
    print(f'rendered {out_mp4} ({total:.1f}s)')

if __name__ == '__main__':
    render(sys.argv[1], sys.argv[2])
