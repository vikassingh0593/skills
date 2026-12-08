#!/usr/bin/env python3
"""Add a user-supplied icon to the local overlay library (used immediately by render.py).

  add_icon.py KEY FILE --label "Display name" [--aliases "a,b"] [--local-dir ./arch-icons-local]

KEY is group.name, e.g. databricks.lakebase. FILE is an SVG (preferred) or a PNG/JPG.
PNG/JPG are trimmed of empty borders, squared and capped at 512 px. A white JPG background is made transparent.
"""
import argparse, json, re, shutil, sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from iconlib import LOCAL_DEFAULT, Registry  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('key')
    ap.add_argument('file')
    ap.add_argument('--label', required=True)
    ap.add_argument('--aliases', default='')
    ap.add_argument('--source', default='user supplied')
    ap.add_argument('--local-dir', default=LOCAL_DEFAULT)
    a = ap.parse_args()
    if not re.fullmatch(r'[a-z0-9_]+\.[a-z0-9_]+', a.key):
        sys.exit('KEY must look like group.name (lowercase, digits, underscores), e.g. databricks.lakebase')
    src = Path(a.file)
    if not src.exists():
        sys.exit(f'no such file: {src}')
    d = Path(a.local_dir)
    grp, name = a.key.split('.', 1)
    (d / grp).mkdir(parents=True, exist_ok=True)
    ext = src.suffix.lower()
    if ext == '.svg':
        try:
            root = ET.parse(src).getroot()
        except ET.ParseError as e:
            sys.exit(f'SVG does not parse: {e}')
        if not root.get('viewBox'):
            print('warning: SVG has no viewBox; it may not scale cleanly')
        rel = f'{grp}/{name}.svg'
        shutil.copy(src, d / rel)
    elif ext in ('.png', '.jpg', '.jpeg', '.webp'):
        from PIL import Image
        im = Image.open(src).convert('RGBA')
        if ext in ('.jpg', '.jpeg'):
            px = im.load()
            for y in range(im.height):
                for x in range(im.width):
                    r, g, b, _ = px[x, y]
                    if r > 245 and g > 245 and b > 245:
                        px[x, y] = (255, 255, 255, 0)
        bb = im.getbbox()
        if bb:
            im = im.crop(bb)
        w, h = im.size
        m = max(w, h)
        if m < 128:
            print(f'warning: only {m}px; it will look soft at 2x. Ask for an SVG or a >=256px PNG.')
        sq = Image.new('RGBA', (m, m), (0, 0, 0, 0))
        sq.paste(im, ((m - w) // 2, (m - h) // 2))
        if m > 512:
            sq = sq.resize((512, 512), Image.LANCZOS)
        rel = f'{grp}/{name}.png'
        sq.save(d / rel, optimize=True)
    else:
        sys.exit('use SVG, PNG or JPG')
    before = Registry().icons.get(a.key, {})
    regp = d / 'registry.json'
    reg = json.load(open(regp)) if regp.exists() else {'icons': {}}
    reg['icons'][a.key] = {'label': a.label, 'file': rel, 'source': a.source,
                           'aliases': [x.strip() for x in a.aliases.split(',') if x.strip()]}
    json.dump(reg, open(regp, 'w'), indent=1)
    note = ' (replaces the stand-in)' if before.get('status') == 'missing' else (' (overrides the pack icon)' if before.get('abspath') else ' (new key)')
    print(f'added {a.key} -> {d / rel}{note}')


if __name__ == '__main__':
    main()
