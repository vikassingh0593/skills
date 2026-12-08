#!/usr/bin/env python3
"""Fold the local overlay icons into a copy of this skill and zip it as a new .skill file.

  package_skill.py --out ./arch-diagram.skill [--local-dir ./arch-icons-local] [--write-pack REPO/skills/arch-diagram/icons/pack.json]

The installed skill is read-only; this builds a new version for the user to add again.
--write-pack also writes the merged icon pack into a checkout of the skills repo, ready to commit.
"""
import argparse, base64, json, shutil, sys, tempfile, zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from iconlib import LOCAL_DEFAULT, SKILL_DIR  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default='arch-diagram.skill')
    ap.add_argument('--local-dir', default=LOCAL_DEFAULT)
    ap.add_argument('--write-pack', help='also write the merged pack.json to this path (e.g. a repo checkout)')
    a = ap.parse_args()
    tmp = Path(tempfile.mkdtemp()) / SKILL_DIR.name
    shutil.copytree(SKILL_DIR, tmp, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    regp = tmp / 'icons' / 'pack.json'
    reg = json.load(open(regp))
    added = []
    loc = Path(a.local_dir)
    if (loc / 'registry.json').exists():
        for k, v in json.load(open(loc / 'registry.json')).get('icons', {}).items():
            f = loc / v['file']
            prev = reg['icons'].get(k, {})
            entry = {'label': v.get('label') or prev.get('label', k), 'source': v.get('source', 'user supplied'),
                     'aliases': sorted(set(prev.get('aliases', [])) | set(v.get('aliases', []))),
                     'ext': f.suffix.lstrip('.').lower(), 'data': base64.b64encode(f.read_bytes()).decode()}
            if v.get('mono'):
                entry['mono'] = v['mono']
            reg['icons'][k] = entry
            added.append(k)
    reg['version'] = int(reg.get('version', 1)) + (1 if added else 0)
    json.dump(reg, open(regp, 'w'), separators=(',', ':'))
    if a.write_pack:
        shutil.copy(regp, a.write_pack)
    out = Path(a.out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        for p in sorted(tmp.rglob('*')):
            if p.is_file():
                z.write(p, Path(SKILL_DIR.name) / p.relative_to(tmp))
    print(json.dumps({'skill_file': str(out), 'icon_pack_version': reg['version'], 'icons_added': added,
                      'size_kb': round(out.stat().st_size / 1024)}, indent=1))


if __name__ == '__main__':
    main()
