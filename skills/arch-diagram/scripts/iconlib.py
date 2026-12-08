"""Icon registry: the bundled pack plus any local overlay folders (icons added in a session)."""
import base64, difflib, hashlib, json, os, re, shutil, tempfile
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
ICON_DIR = SKILL_DIR / 'icons'
LOCAL_DEFAULT = 'arch-icons-local'


def local_dirs(extra=None):
    out = []
    for d in (extra, os.environ.get('ARCH_ICONS_LOCAL'), LOCAL_DEFAULT):
        if not d:
            continue
        p = Path(d).expanduser().resolve()
        if (p / 'registry.json').exists() and p not in out:
            out.append(p)
    return out


def _norm(s):
    return re.sub(r'[^a-z0-9]+', ' ', s.lower()).strip()


PACK = ICON_DIR / 'pack.json'


def _cache_root():
    for c in (os.environ.get('ARCH_ICONS_CACHE'), os.environ.get('XDG_CACHE_HOME') and Path(os.environ['XDG_CACHE_HOME']) / 'arch-diagram',
              Path.home() / '.cache' / 'arch-diagram', Path(tempfile.gettempdir()) / 'arch-diagram-cache'):
        if not c:
            continue
        c = Path(c)
        try:
            c.mkdir(parents=True, exist_ok=True)
            probe = c / '.w'
            probe.write_text('ok')
            probe.unlink()
            return c
        except OSError:
            continue
    raise SystemExit('no writable cache directory for icons; set ARCH_ICONS_CACHE')


def unpack_pack():
    """Icons ship inside one pack.json (keeps the skill under the file limit). Unpack once to a cache dir."""
    raw = PACK.read_bytes()
    digest = hashlib.sha1(raw).hexdigest()[:12]
    target = _cache_root() / f'pack-{digest}'
    pack = json.loads(raw)
    if not (target / '.done').exists():
        tmp = Path(tempfile.mkdtemp(dir=target.parent))
        for k, v in pack['icons'].items():
            if v.get('data'):
                (tmp / f'{k}.{v["ext"]}').write_bytes(base64.b64decode(v['data']))
        (tmp / '.done').write_text('ok')
        try:
            tmp.rename(target)
        except OSError:  # another process won the race
            shutil.rmtree(tmp, ignore_errors=True)
    return pack, target


class Registry:
    def __init__(self, extra_local=None):
        base, cache = unpack_pack()
        self.version = base.get('version', 1)
        self.icons = {}
        for k, v in base['icons'].items():
            v = {kk: vv for kk, vv in v.items() if kk != 'data'}
            v['origin'] = 'pack'
            if v.get('ext'):
                v['abspath'] = str(cache / f'{k}.{v["ext"]}')
            self.icons[k] = v
        for d in local_dirs(extra_local):
            loc = json.load(open(d / 'registry.json'))
            for k, v in loc.get('icons', {}).items():
                prev = self.icons.get(k, {})
                merged = {'label': v.get('label') or prev.get('label', k),
                          'aliases': sorted(set(prev.get('aliases', [])) | set(v.get('aliases', []))),
                          'file': v['file'], 'abspath': str(d / v['file']),
                          'source': v.get('source', 'user supplied'), 'origin': f'local:{d}'}
                if v.get('mono'):
                    merged['mono'] = v['mono']
                self.icons[k] = merged

    # ---------- lookup ----------
    def search(self, term, n=8):
        t = _norm(term)
        scored = []
        for k, v in self.icons.items():
            cands = [k, k.split('.', 1)[-1], v.get('label', '')] + list(v.get('aliases', []))
            best = 0.0
            for c in cands:
                c = _norm(c)
                if not c:
                    continue
                if c == t:
                    s = 100
                elif t in c or c in t:
                    s = 80 - abs(len(c) - len(t)) * 0.5
                else:
                    s = difflib.SequenceMatcher(None, t, c).ratio() * 60
                best = max(best, s)
            if best >= 35:
                scored.append((best, k))
        scored.sort(key=lambda x: (-x[0], x[1]))
        return [k for _, k in scored[:n]]

    def resolve(self, key, _depth=0):
        """Return dict(path, mono, badge_path, status, key, label). status: ok | missing | unknown | file | none"""
        if key in (None, '', 'none'):
            return {'status': 'none', 'key': key}
        if key.startswith('file:'):
            p = Path(key[5:]).expanduser()
            if p.exists():
                return {'status': 'file', 'key': key, 'path': str(p.resolve()), 'mono': None, 'badge_path': None}
            return {'status': 'unknown', 'key': key, 'suggest': [], 'path': self.icons['generic.box']['abspath'],
                    'mono': 'stroke', 'badge_path': None}
        v = self.icons.get(key)
        if v is None:
            g = self.icons['generic.box']
            return {'status': 'unknown', 'key': key, 'suggest': self.search(key.split('.')[-1].replace('_', ' ')),
                    'path': g['abspath'], 'mono': 'stroke', 'badge_path': None}
        if v.get('abspath'):
            return {'status': 'ok', 'key': key, 'label': v.get('label'), 'path': v['abspath'],
                    'mono': v.get('mono'), 'badge_path': None}
        # missing: use fallback (+ optional badge)
        fb = self.resolve(v.get('fallback') or 'generic.box', _depth + 1) if _depth < 4 else self.resolve('generic.box')
        badge = None
        if v.get('badge') and self.icons.get(v['badge'], {}).get('abspath'):
            badge = self.icons[v['badge']]['abspath']
        return {'status': 'missing', 'key': key, 'label': v.get('label'), 'path': fb['path'], 'mono': fb.get('mono'),
                'badge_path': badge, 'fallback': v.get('fallback'), 'note': v.get('note', '')}


def icon_data_uri(path, stroke_color=None, for_drawio=False):
    p = Path(path)
    if p.suffix.lower() == '.svg':
        s = p.read_text(encoding='utf-8', errors='ignore')
        if stroke_color:
            s = s.replace('currentColor', stroke_color)
        b = base64.b64encode(s.encode()).decode()
        return f'data:image/svg+xml,{b}' if for_drawio else f'data:image/svg+xml;base64,{b}'
    mime = 'image/png' if p.suffix.lower() == '.png' else 'image/jpeg'
    b = base64.b64encode(p.read_bytes()).decode()
    return f'data:{mime},{b}' if for_drawio else f'data:{mime};base64,{b}'
