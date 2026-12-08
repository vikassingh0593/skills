#!/usr/bin/env python3
"""Validate skills and build upload-ready .skill files into dist/.

  python3 tools/build.py              # every folder in skills/
  python3 tools/build.py arch-diagram # just one

Checks (claude.ai limits): SKILL.md frontmatter has name (= folder name, <= 64 chars) and
description (<= 200 chars, no angle brackets); at most 200 files. Output: dist/<name>.zip with the
skill folder at the top level, which is what Claude's "Upload a skill" expects.
Zips are deterministic (fixed timestamps), so a rebuild without changes gives an identical file.
"""
import re, sys, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILLS, DIST = ROOT / 'skills', ROOT / 'dist'
MAX_FILES = 200
SKIP = {'__pycache__', '.DS_Store', 'arch-icons-local', 'out'}


def files_of(d):
    return sorted(p for p in d.rglob('*') if p.is_file() and not any(part in SKIP for part in p.relative_to(d).parts)
                  and p.suffix != '.pyc')


def check(d):
    errs = []
    sk = d / 'SKILL.md'
    if not sk.exists():
        return ['missing SKILL.md']
    m = re.match(r'^---\n(.*?)\n---\n', sk.read_text(encoding='utf-8'), re.S)
    if not m:
        return ['SKILL.md has no frontmatter']
    fm = dict(re.findall(r'^(\w+):\s*(.*)$', m.group(1), re.M))
    if len(fm.get('name', '')) > 64:
        errs.append('name longer than 64 chars')
    if fm.get('name') != d.name:
        errs.append(f"frontmatter name '{fm.get('name')}' must match folder '{d.name}'")
    desc = fm.get('description', '')
    if not desc:
        errs.append('description missing')
    if len(desc) > 200 or '<' in desc or '>' in desc:
        errs.append(f'description is {len(desc)} chars; claude.ai allows 200, no angle brackets')
    n = len(files_of(d))
    if n > MAX_FILES:
        errs.append(f'{n} files; a saved skill can hold {MAX_FILES}. Bundle assets into fewer files.')
    return errs


def build(d):
    DIST.mkdir(exist_ok=True)
    out = DIST / f'{d.name}.zip'
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        for p in files_of(d):
            zi = zipfile.ZipInfo(str(Path(d.name) / p.relative_to(d)), date_time=(1980, 1, 1, 0, 0, 0))
            zi.external_attr = (0o755 if p.suffix in ('.py', '.sh') else 0o644) << 16
            zi.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(zi, p.read_bytes())
    return out


def main():
    names = sys.argv[1:] or sorted(p.name for p in SKILLS.iterdir() if p.is_dir())
    bad = False
    for name in names:
        d = SKILLS / name
        errs = check(d) if d.is_dir() else [f'no folder skills/{name}']
        if errs:
            bad = True
            print(f'FAIL {name}: ' + '; '.join(errs))
            continue
        out = build(d)
        print(f'ok   {name}: {len(files_of(d))} files -> {out.relative_to(ROOT)} ({out.stat().st_size // 1024} KB)')
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
