"""Viralyst engine v3 (file kept as render2.py)
v3: hook text on frame 0 (sb["hook"]), cuts every <=2.2s (sc["clips"] list optional),
synth music bed + whoosh/pop/riser SFX, af_heart voice, follow CTA at the end.
Viralyst engine v2: full-screen B-roll + word-by-word captions + Kokoro voice.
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
VOICE = os.environ.get('VIRALYST_VOICE', 'af_heart')
SHOT = 2.2  # max seconds per shot before a cut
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
        s, sr = k.create(sc['say'], voice=sc.get('voice', VOICE), speed=sc.get('speed', speed), lang='en-us')
        idx = np.where(np.abs(s) > 0.01)[0]; s = s[max(0, idx[0]-300):idx[-1]+600]
        d = len(s)/sr; gap = sc.get('pause', 0.18)
        out.append({'start': t, 'speech': d, 'end': t+d+gap})
        parts += [s, np.zeros(int(gap*sr), dtype=s.dtype)]; t += d+gap
    tail = scenes[-1].get('hold', 1.0); parts.append(np.zeros(int(tail*sr), dtype=parts[0].dtype)); out[-1]['end'] = t+tail
    sf.write(wav, np.concatenate(parts), sr); return out


SR = 24000
def _env(n, a=0.005, r=0.2):
    t = np.arange(n)/SR; return np.minimum(1, t/a)*np.exp(-t/r)

def whoosh(dur=0.38, level=0.22):
    n = int(dur*SR); x = np.random.randn(n)
    y = np.zeros(n); k = 0.0
    for i in range(n):  # time-varying one-pole lowpass: sweep up then down
        p = i/n; c = 0.02 + 0.35*math.sin(math.pi*p)
        k += c*(x[i]-k); y[i] = k
    env = np.sin(np.pi*np.linspace(0, 1, n))**2
    y = y*env; return level*y/ (np.abs(y).max()+1e-9)

def pop(level=0.25):
    n = int(0.07*SR); t = np.arange(n)/SR
    f = 950*np.exp(-t*18)+380; ph = 2*np.pi*np.cumsum(f)/SR
    return level*np.sin(ph)*_env(n, 0.002, 0.03)

def riser(dur=0.9, level=0.16):
    n = int(dur*SR); x = np.random.randn(n); y = np.zeros(n); k = 0.0
    for i in range(n):
        c = 0.01 + 0.4*(i/n)**2; k += c*(x[i]-k); y[i] = k
    y = y/(np.abs(y).max()+1e-9); return level*y*np.linspace(0, 1, n)**2

def music_bed(total, seed=0, bpm=104):
    rng = np.random.default_rng(seed); n = int(total*SR)+SR; out = np.zeros(n)
    beat = 60/bpm; roots = [[220.0, 261.63, 329.63], [174.61, 220.0, 261.63], [196.0, 246.94, 293.66], [164.81, 196.0, 246.94]]
    off = int(rng.integers(0, 4)); roots = roots[off:]+roots[:off]
    t = np.arange(n)/SR; bar = 4*beat
    for b in range(int(total/bar)+2):  # warm pad, one chord per bar
        s0 = int(b*bar*SR); s1 = min(n, int((b+1)*bar*SR)+int(0.3*SR))
        if s0 >= n: break
        tt = t[s0:s1]-t[s0]; chord = roots[b % 4]; seg = np.zeros(s1-s0)
        for f in chord:
            for det in (0.998, 1.002):
                seg += np.sin(2*np.pi*f*det*tt) + 0.3*np.sin(2*np.pi*2*f*det*tt)
        e = np.minimum(1, tt/0.25)*np.minimum(1, np.maximum(0, (bar+0.3-tt)/0.3))
        out[s0:s1] += 0.018*seg*e
    kick_n = int(0.25*SR); kt = np.arange(kick_n)/SR
    kick = np.sin(2*np.pi*(48+70*np.exp(-kt*30))*kt)*_env(kick_n, 0.002, 0.09)
    hat = np.random.default_rng(seed+1).standard_normal(int(0.04*SR)); hat = np.diff(hat, prepend=0)*_env(len(hat), 0.001, 0.012)
    for i in range(int(total/beat)+2):
        s = int(i*beat*SR)
        if s+kick_n < n and i % 2 == 0: out[s:s+kick_n] += 0.16*kick
        h = int((i+0.5)*beat*SR)
        if h+len(hat) < n: out[h:h+len(hat)] += 0.035*hat
    fade = np.minimum(1, t/0.6)*np.minimum(1, np.maximum(0, (total-t)/0.8))
    return (out*fade)[:int(total*SR)]

def mix_audio(wav, cuts, bigs, final_at, total, seed):
    import soundfile as sf
    v, sr = sf.read(wav); n = int(total*SR)+1
    v = np.pad(v, (0, max(0, n-len(v))))[:n]
    m = music_bed(total, seed); m = np.pad(m, (0, n-len(m)))
    # duck music under speech
    envv = np.convolve(np.abs(v), np.ones(2400)/2400, mode='same'); duck = 1-0.45*np.clip(envv/0.03, 0, 1)
    mix = v + 0.55*m*duck
    def add(sig, at):
        s = int(at*SR)
        if 0 <= s < n: e = min(n, s+len(sig)); mix[s:e] += sig[:e-s]
    for c, strong in cuts: add(whoosh(level=0.2 if strong else 0.1), max(0, c-0.17))
    for b in bigs: add(pop(), b)
    if final_at: rz = riser(); add(rz, final_at-len(rz)/SR)
    mix = mix/max(1.0, np.abs(mix).max()/0.97)
    sf.write(wav, mix, SR)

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

def cta_layer(a):
    L = Image.new('RGBA', (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(L)
    f = font(FONT_CAP, 58); s = 'FOLLOW FOR ONE A DAY'
    w = d.textlength(s, font=f); x = (W-w)/2; y = 1500
    d.rounded_rectangle([x-34, y-18, x+w+34, y+80], radius=46, fill=(255, 222, 60, int(235*a)))
    d.text((x, y), s, font=f, fill=(0, 0, 0, int(255*a))); return L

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
    T = voice(scenes, sb.get('speed', 1.15), wav, models); total = T[-1]['end']
    VIG = vignette()
    vtmp = out_mp4[:-4] + '.v.mp4'
    enc = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
        '-c:v', 'libx264', '-preset', 'medium', '-crf', '20', '-pix_fmt', 'yuv420p', vtmp], stdin=subprocess.PIPE)
    frame_no = 0; cuts = []; bigs = []; shot_i = 0
    hook = sb.get('hook')
    for si, sc in enumerate(scenes):
        st, en = T[si]['start'], T[si]['end']
        wts = word_times(sc['say'], st, T[si]['speech'])
        chs = chunks(wts); hl = set(w.lower() for w in sc.get('hl', []))
        clips = sc.get('clips') or [sc['clip']]
        dur = en-st; nshots = max(1, int(math.ceil(dur/SHOT - 0.15)))
        bounds = [st + dur*k/nshots for k in range(nshots+1)]
        big = hook if (si == 0 and hook) else sc.get('big')
        big_at = 0.0 if (si == 0 and hook) else sc.get('big_at', 0.05)
        big_col = sb.get('hook_color', 'yellow') if (si == 0 and hook) else sc.get('big_color', 'yellow')
        if big and not (si == 0 and hook): bigs.append(st+big_at)
        for k in range(nshots):
            s0, s1 = bounds[k], bounds[k+1]
            if si > 0 or k > 0: cuts.append((s0, k == 0))
            cl = clips[k % len(clips)]; reuse = k // len(clips)
            path = fetch(cl)
            gen = scene_frames(path, sc.get('start', 0) + reuse*1.8 + (0 if len(clips) > 1 else 0), s1-s0, shot_i); shot_i += 1
            target_end = int(round(s1*FPS)); shot_start = frame_no; last = None
            while frame_no < target_end:
                try: img = next(gen).convert('RGB'); last = img
                except StopIteration: img = last.copy() if last else Image.new('RGB', (W, H))
                t = frame_no/FPS; lt = t-st
                img = img.copy(); img.paste(VIG, (0, 0), VIG)
                cur = None
                for c in chs:
                    if c[0][1] <= t < c[-1][2] + 0.12: cur = c
                if cur is None and chs and t >= chs[-1][-1][2]: cur = chs[-1]
                if cur:
                    ai = max([i for i, w in enumerate(cur) if w[1] <= t] or [0])
                    p_ = ease((t-cur[0][1])/0.12)
                    L = caption_layer(cur, ai, p_, hl); img.paste(L, (0, 0), L)
                if big and lt >= big_at:
                    p_ = 1.0 if (si == 0 and hook) else ease((lt-big_at)/0.18)
                    L = big_layer(big, big_col, p_); img.paste(L, (0, 0), L)
                if si == len(scenes)-1 and t > T[si]['start']+T[si]['speech']+0.1:
                    a = ease((t-(T[si]['start']+T[si]['speech']+0.1))/0.25)
                    L = cta_layer(a); img.paste(L, (0, 0), L)
                chrome(img, t, total, show_brand=si > 0)
                if (si > 0 or k > 0) and frame_no-shot_start < 2:
                    img = Image.blend(img, Image.new('RGB', (W, H), (255, 255, 255)), 0.18 if k == 0 else 0.08)
                enc.stdin.write(img.tobytes()); frame_no += 1
            gen.close()
    enc.stdin.close(); enc.wait()
    if enc.returncode: raise SystemExit('encode failed')
    final_at = T[-1]['start'] if len(scenes) > 1 else None
    mix_audio(wav, cuts, bigs, final_at, total, seed=int(hashlib.md5(sb_path.encode()).hexdigest()[:6], 16))
    subprocess.check_call(['ffmpeg', '-y', '-loglevel', 'error', '-i', vtmp, '-i', wav, '-af', 'loudnorm=I=-14:TP=-1.5',
        '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-shortest', '-movflags', '+faststart', out_mp4])
    os.remove(wav); os.remove(vtmp)
    print(f'rendered {out_mp4} ({total:.1f}s)')

if __name__ == '__main__':
    render(sys.argv[1], sys.argv[2])
