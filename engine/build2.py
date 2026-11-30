"""Render every storyboards2/*.json that has no videos/*.mp4 yet (engine v2)."""
import glob, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from render2 import render
root = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
os.makedirs(os.path.join(root, 'videos'), exist_ok=True)
n = 0
for sb in sorted(glob.glob(os.path.join(root, 'storyboards2', '*.json'))):
    out = os.path.join(root, 'videos', os.path.splitext(os.path.basename(sb))[0] + '.mp4')
    if os.path.exists(out): continue
    try:
        render(sb, out); n += 1
    except BaseException as e:
        import traceback; os.makedirs(os.path.join(root, 'logs'), exist_ok=True)
        open(os.path.join(root, 'logs', os.path.basename(sb) + '.error.txt'), 'w').write(traceback.format_exc())
        if os.path.exists(out): os.remove(out)
print(f'{n} new video(s)')
