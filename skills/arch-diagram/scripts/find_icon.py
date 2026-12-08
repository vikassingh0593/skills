#!/usr/bin/env python3
"""Look up icon keys.

  find_icon.py "azure data factory" lakebase "vector db"   # best matches per term
  find_icon.py --list [prefix]                             # all keys (optionally under a prefix, e.g. gcp)
  find_icon.py --missing                                   # keys that have no real logo yet (use a fallback)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from iconlib import Registry  # noqa: E402


def line(reg, k):
    v = reg.icons[k]
    if v.get('abspath'):
        tag = 'ok' if v['origin'] == 'pack' else 'ok (local)'
    else:
        tag = f"MISSING -> {v.get('fallback')}" + (f" + {v.get('badge')} badge" if v.get('badge') else '')
    return f"  {k:<36} {v.get('label', ''):<30} {tag}"


def main():
    a = sys.argv[1:]
    reg = Registry()
    if not a:
        print(__doc__)
        return
    if a[0] == '--list':
        pre = a[1] if len(a) > 1 else ''
        for k in sorted(reg.icons):
            if k.startswith(pre):
                print(line(reg, k))
        return
    if a[0] == '--missing':
        for k in sorted(reg.icons):
            if not reg.icons[k].get('abspath'):
                print(line(reg, k))
        return
    for term in a:
        hits = reg.search(term)
        print(f'{term}:')
        print('\n'.join(line(reg, k) for k in hits) if hits else '  (no match: use a generic.* icon and report it as missing)')


if __name__ == '__main__':
    main()
