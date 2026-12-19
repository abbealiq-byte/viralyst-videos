"""Pexels clip search for Viralyst (runs in GitHub Actions, needs secret PEXELS_API_KEY).
Request: clipsearch/requests/<name>.txt, one search query per line.
Result:  clipsearch/results/<name>.json (+ .md) with up to 6 portrait clips per query:
         mp4 link (1080x1920 when available), duration, photographer, preview image.
"""
import json, os, sys, glob, urllib.request, urllib.parse

KEY = os.environ.get('PEXELS_API_KEY')
REQ, RES = 'clipsearch/requests', 'clipsearch/results'

def search(q, n=6):
    url = 'https://api.pexels.com/videos/search?' + urllib.parse.urlencode(
        {'query': q, 'orientation': 'portrait', 'per_page': n, 'size': 'medium'})
    r = urllib.request.Request(url, headers={'Authorization': KEY, 'User-Agent': 'viralyst-clipsearch'})
    data = json.load(urllib.request.urlopen(r, timeout=30))
    out = []
    for v in data.get('videos', []):
        files = [f for f in v['video_files'] if f.get('file_type') == 'video/mp4' and f.get('width') and f['height'] > f['width']]
        if not files: continue
        best = min(files, key=lambda f: (abs(f['height'] - 1920), -f['height']))
        out.append({'id': v['id'], 'duration': v['duration'], 'by': v['user']['name'],
                    'mp4': best['link'], 'w': best['width'], 'h': best['height'],
                    'preview': v.get('image'), 'page': v.get('url')})
    return out

def main():
    if not KEY: sys.exit('PEXELS_API_KEY secret missing')
    os.makedirs(RES, exist_ok=True)
    for p in sorted(glob.glob(f'{REQ}/*.txt')):
        name = os.path.basename(p)[:-4]; outp = f'{RES}/{name}.json'
        if os.path.exists(outp): continue
        res = {}
        for q in [l.strip() for l in open(p) if l.strip()]:
            try: res[q] = search(q)
            except Exception as e: res[q] = {'error': str(e)}
        json.dump(res, open(outp, 'w'), ensure_ascii=False, indent=1)
        with open(f'{RES}/{name}.md', 'w') as f:
            for q, vs in res.items():
                f.write(f'## {q}\n')
                for v in (vs if isinstance(vs, list) else []):
                    f.write(f"- {v['duration']}s {v['w']}x{v['h']} by {v['by']}: {v['mp4']}\n")
        print('done', name)

if __name__ == '__main__':
    main()
