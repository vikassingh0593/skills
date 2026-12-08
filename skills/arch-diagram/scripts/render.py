#!/usr/bin/env python3
"""Render an architecture diagram spec (YAML) to SVG, PNG and draw.io using real vendor icons.

usage: render.py spec.yaml [--out-dir DIR] [--name BASE] [--formats svg,png,drawio]
                           [--preset deck|linkedin|readme|auto] [--theme light|dark] [--png-scale 2]
Graphviz decides placement and routing; this script draws every element itself.
"""
import argparse, json, math, re, shutil, subprocess, sys, html
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from iconlib import Registry, icon_data_uri  # noqa: E402

# ------------------------------------------------------------------ fonts
FONT_FAMILY = "Inter, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif"
_FONT_CACHE = {}


def _font_file(weight):
    cands = {
        'regular': ['/usr/share/fonts/opentype/inter/Inter-Regular.otf', '/usr/share/fonts/truetype/inter/Inter-Regular.ttf'],
        'semibold': ['/usr/share/fonts/opentype/inter/Inter-SemiBold.otf', '/usr/share/fonts/truetype/inter/Inter-SemiBold.ttf'],
    }[weight]
    for c in cands:
        if Path(c).exists():
            return c
    try:
        q = 'Inter:weight=600' if weight == 'semibold' else 'Inter'
        f = subprocess.run(['fc-match', '-f', '%{file}', q], capture_output=True, text=True).stdout.strip()
        return f or None
    except Exception:
        return None


def text_w(s, size, weight='regular'):
    key = (weight, round(size, 1))
    if key not in _FONT_CACHE:
        try:
            from PIL import ImageFont
            f = _font_file(weight)
            _FONT_CACHE[key] = ImageFont.truetype(f, int(round(size))) if f else None
        except Exception:
            _FONT_CACHE[key] = None
    f = _FONT_CACHE[key]
    return f.getlength(s) if f else len(s) * size * (0.58 if weight == 'semibold' else 0.55)


def wrap(text, size, weight, maxw):
    lines = []
    for para in str(text).split('\n'):
        words, cur = para.split(), ''
        for w in words:
            t = (cur + ' ' + w).strip()
            if cur and text_w(t, size, weight) > maxw:
                lines.append(cur)
                cur = w
            else:
                cur = t
        lines.append(cur)
    return [l for l in lines if l is not None]


def esc(s):
    return html.escape(str(s), quote=True)


# ------------------------------------------------------------------ themes
THEMES = {
    'light': dict(bg='#FFFFFF', text='#0F172A', sub='#64748B', edge='#64748B', accent='#2563EB', muted='#94A3B8',
                  pill_bg='#FFFFFF', generic='#475569', tile=None, card_fill='#FFFFFF', card_stroke='#CBD5E1'),
    'dark': dict(bg='#0B1220', text='#E2E8F0', sub='#94A3B8', edge='#94A3B8', accent='#60A5FA', muted='#64748B',
                 pill_bg='#0B1220', generic='#334155', tile='#F1F5F9', card_fill='#111A2E', card_stroke='#334155'),
}
# group styles: fill, stroke, dash, header colour   (light, dark)
GROUP_STYLES = {
    'boundary': (('none', '#CBD5E1', None, '#334155'), ('none', '#334155', None, '#CBD5E1')),
    'cloud': (('#F8FAFC', '#94A3B8', '6 4', '#334155'), ('#0F172A', '#475569', '6 4', '#CBD5E1')),
    'zone': (('#F1F5F9', 'none', None, '#334155'), ('#111A2E', 'none', None, '#CBD5E1')),
    'plain': (('none', 'none', None, '#334155'), ('none', 'none', None, '#CBD5E1')),
    'accent': (('#EFF6FF', '#BFDBFE', None, '#1D4ED8'), ('#0F1E3A', '#1E3A8A', None, '#93C5FD')),
    'bronze': (('#FBF1E8', '#E8C9AE', None, '#9A5B2B'), ('#2A1C12', '#6B4423', None, '#E8B48A')),
    'silver': (('#F1F4F7', '#CDD5DE', None, '#475569'), ('#1A2230', '#475569', None, '#CBD5E1')),
    'gold': (('#FDF7E3', '#EED9A0', None, '#8A6D12'), ('#2A2410', '#6B5A1E', None, '#F0D27A')),
    'azure': (('#F3F8FD', '#0078D4', '6 4', '#005A9E'), ('#0C1A2B', '#2B88D8', '6 4', '#7FC1F5')),
    'gcp': (('#F4F8FE', '#4285F4', '6 4', '#1A56C4'), ('#0D1830', '#4285F4', '6 4', '#8AB4F8')),
    'aws': (('#FFF9F0', '#FF9900', '6 4', '#B26B00'), ('#231A0D', '#FF9900', '6 4', '#FFC266')),
    'databricks': (('#FFF6F4', '#FF3621', None, '#C2290F'), ('#2A1210', '#FF3621', None, '#FF8A7A')),
    'snowflake': (('#F1FAFD', '#29B5E8', None, '#11759A'), ('#0B2029', '#29B5E8', None, '#7FD3F2')),
    'onprem': (('#F8FAFC', '#64748B', '2 3', '#334155'), ('#0F172A', '#64748B', '2 3', '#CBD5E1')),
}
GROUP_STYLES['panel'] = (('#F3F4F6', '#D6DAE1', None, '#4B5563'), ('#111827', '#374151', None, '#CBD5E1'))
CARD_W, CARD_PAD, CARD_TILE = 300, 14, 44
CARD_TITLE, CARD_TLH, CARD_DESC, CARD_DLH = 15.5, 20, 13, 17.5
STEP_BG = {'light': '#111827', 'dark': '#E2E8F0'}
STEP_FG = {'light': '#FFFFFF', 'dark': '#0B1220'}
STEP_SIZE, STEP_LH = 14.5, 20


def mix(c, other, t):
    """Blend colour c towards other by t (0..1)."""
    def rgb(h):
        h = h.lstrip('#')
        return [int(h[k:k + 2], 16) for k in (0, 2, 4)]
    a, b = rgb(c), rgb(other)
    return '#' + ''.join(f'{round(x * (1 - t) + y * t):02X}' for x, y in zip(a, b))


def wrap_tokens(tokens, size, maxw):
    """tokens: [(word, weight, colour)] -> lines of tokens, greedy."""
    lines, cur, curw = [], [], 0.0
    for tok in tokens:
        w = text_w(tok[0], size, tok[1])
        sp = text_w(' ', size, tok[1])
        if cur and curw + w > maxw:
            lines.append(cur)
            cur, curw = [], 0.0
        cur.append(tok)
        curw += w + sp
    if cur:
        lines.append(cur)
    return lines


PRESETS = {'deck': (1920, 1080, 'LR'), 'linkedin': (1080, 1350, 'TB'), 'readme': (1600, 900, 'LR'), 'auto': (None, None, 'LR')}

ICON_GAP = 6
LABEL_SIZE = 13
SUB_SIZE = 11
LABEL_LH = 16
SUB_LH = 14
HEADER_SIZE = 13
HEADER_H = 30


# ------------------------------------------------------------------ geometry helpers
def rect_overlap(a, b, pad=0):
    return not (a[2] + pad <= b[0] or b[2] + pad <= a[0] or a[3] + pad <= b[1] or b[3] + pad <= a[1])


def overlap_area(a, b):
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    return max(0, w) * max(0, h)


def dedupe(pts, eps=0.5):
    out = []
    for p in pts:
        if not out or abs(out[-1][0] - p[0]) > eps or abs(out[-1][1] - p[1]) > eps:
            out.append(p)
    # drop collinear middle points
    res = []
    for p in out:
        while len(res) >= 2:
            a, b = res[-2], res[-1]
            if (abs(a[0] - b[0]) < eps and abs(b[0] - p[0]) < eps) or (abs(a[1] - b[1]) < eps and abs(b[1] - p[1]) < eps):
                res.pop()
            else:
                break
        res.append(p)
    return res


def rounded_path(pts, r=8):
    if len(pts) < 2:
        return ''
    d = f'M{pts[0][0]:.1f},{pts[0][1]:.1f}'
    for i in range(1, len(pts) - 1):
        p0, p1, p2 = pts[i - 1], pts[i], pts[i + 1]
        l1 = math.dist(p0, p1)
        l2 = math.dist(p1, p2)
        rr = min(r, l1 / 2, l2 / 2)
        if rr < 1:
            d += f' L{p1[0]:.1f},{p1[1]:.1f}'
            continue
        a = (p1[0] + (p0[0] - p1[0]) * rr / l1, p1[1] + (p0[1] - p1[1]) * rr / l1)
        b = (p1[0] + (p2[0] - p1[0]) * rr / l2, p1[1] + (p2[1] - p1[1]) * rr / l2)
        d += f' L{a[0]:.1f},{a[1]:.1f} Q{p1[0]:.1f},{p1[1]:.1f} {b[0]:.1f},{b[1]:.1f}'
    d += f' L{pts[-1][0]:.1f},{pts[-1][1]:.1f}'
    return d


# ------------------------------------------------------------------ main renderer
class Renderer:
    def __init__(self, spec, args, spec_dir):
        self.spec = spec
        self.args = args
        self.spec_dir = spec_dir
        self.reg = Registry(args.icons_local)
        self.preset = args.preset or spec.get('preset', 'deck')
        if self.preset not in PRESETS:
            sys.exit(f'unknown preset {self.preset}')
        self.theme_name = args.theme or spec.get('theme', 'light')
        self.T = THEMES[self.theme_name]
        self.dir = (spec.get('direction') or PRESETS[self.preset][2]).upper()
        self.edge_mode = spec.get('edges_style', 'ortho')
        self.S = float(spec.get('icon_size', 48))
        self.label_max = float(spec.get('label_width', 140))
        sp = spec.get('spacing', {}) or {}
        self.nodesep = float(sp.get('nodesep', 14 if self.dir == 'LR' else 40))
        self.ranksep = float(sp.get('ranksep', 70))
        self.warnings, self.missing, self.unknown = [], {}, {}
        self.transparent = spec.get('background') == 'transparent'
        self.layout_mode = spec.get('layout', 'graph')
        self.caps = spec.get('group_headers', 'caps' if self.layout_mode == 'grid' else 'normal') == 'caps'
        self.roles = {k: dict(v) for k, v in (spec.get('roles') or {}).items()}
        self.step_bg = spec.get('step_color') or STEP_BG[self.theme_name]
        self.step_fg = '#FFFFFF' if spec.get('step_color') else STEP_FG[self.theme_name]

    # ---------- spec normalisation ----------
    KEYS = {
        'node': {'id', 'label', 'desc', 'sublabel', 'icon', 'group', 'emphasis', 'style', 'role', 'at', 'span', 'w', 'stretch', 'steps'},
        'edge': {'from', 'to', 'label', 'step', 'style', 'both', 'color', 'constraint', 'minlen', 'weight', 'tailport', 'headport'},
        'group': {'id', 'label', 'style', 'icon', 'parent', 'padding', 'fill', 'fill_dark', 'stroke', 'dashed', 'header_color'},
        'step': {'n', 'title', 'text', 'stops', 'note'},
    }

    def _check_keys(self, kind, obj, name):
        extra = [k for k in obj if k not in self.KEYS[kind] and not str(k).startswith('_')]
        if extra:
            self.warnings.append(f"{kind} {name}: unknown key(s) {extra}. If text was cut short, quote values that contain "
                                 "commas or colons inside {...}")

    def load(self):
        s = self.spec
        for i, st in enumerate(s.get('steps') or []):
            if isinstance(st, dict):
                self._check_keys('step', st, st.get('n', i + 1))
        self.groups = {}
        for g in s.get('groups', []) or []:
            g = dict(g)
            self._check_keys('group', g, g.get('id'))
            g.setdefault('style', 'boundary')
            if g['style'] not in GROUP_STYLES:
                self.warnings.append(f"group {g['id']}: unknown style {g['style']}, using boundary")
                g['style'] = 'boundary'
            self.groups[g['id']] = g
        self.nodes = {}
        for n in s.get('nodes', []) or []:
            n = dict(n)
            self._check_keys('node', n, n.get('id'))
            if n['id'] in self.groups:
                sys.exit(f"id clash: {n['id']} is both a node and a group")
            if n.get('group') and n['group'] not in self.groups:
                sys.exit(f"node {n['id']}: unknown group {n['group']}")
            n.setdefault('style', 'card' if self.layout_mode == 'grid' else 'icon')
            if n['style'] not in ('card', 'icon'):
                self.warnings.append(f"node {n['id']}: unknown style {n['style']}, using icon")
                n['style'] = 'icon'
            if n.get('role') and n['role'] not in self.roles:
                self.warnings.append(f"node {n['id']}: role '{n['role']}' not defined under roles:")
            self.nodes[n['id']] = n
        for g in self.groups.values():
            if g.get('parent') and g['parent'] not in self.groups:
                sys.exit(f"group {g['id']}: unknown parent {g['parent']}")
        self.edges = []
        for i, e in enumerate(s.get('edges', []) or []):
            e = dict(e)
            self._check_keys('edge', e, f"{e.get('from')}->{e.get('to')}")
            for end in ('from', 'to'):
                if e[end] not in self.nodes and e[end] not in self.groups:
                    sys.exit(f"edge {i}: unknown {end} '{e[end]}'")
            e['i'] = i
            self.edges.append(e)
        # resolve icons
        for n in self.nodes.values():
            r = self.reg.resolve(n.get('icon'))
            n['_icon'] = r
            if r['status'] == 'missing':
                self.missing[r['key']] = {'label': r.get('label'), 'used': r.get('fallback'), 'badge': bool(r.get('badge_path')),
                                          'note': r.get('note', ''), 'node': n['id']}
            elif r['status'] == 'unknown':
                self.unknown[r['key']] = {'node': n['id'], 'suggest': r.get('suggest', [])}
        for g in self.groups.values():
            g['_icon'] = self.reg.resolve(g.get('icon')) if g.get('icon') else {'status': 'none'}
            if g['_icon']['status'] == 'unknown':
                self.unknown[g['icon']] = {'node': g['id'], 'suggest': g['_icon'].get('suggest', [])}
            elif g['_icon']['status'] == 'missing':
                self.missing[g['icon']] = {'label': g['_icon'].get('label'), 'used': g['_icon'].get('fallback'),
                                           'badge': False, 'note': '', 'node': g['id']}

    # ---------- node geometry ----------
    def measure(self):
        S = self.S
        for n in self.nodes.values():
            has_icon = n['_icon']['status'] != 'none'
            if n['style'] == 'card':
                w = float(n.get('w', self.spec.get('card_width', CARD_W)))
                n['_w'], n['_h'] = w, self.card_size(n, w)
                n['_pad_top'] = 0
                n['_lines'], n['_sub'], n['_tw'], n['_th'] = n['_title'], n['_desc'], w, n['_h']
                continue
            n['_lines'] = wrap(n.get('label', n['id']), LABEL_SIZE, 'semibold', self.label_max)
            n['_sub'] = wrap(n['sublabel'], SUB_SIZE, 'regular', self.label_max) if n.get('sublabel') else []
            tw = max([text_w(l, LABEL_SIZE, 'semibold') for l in n['_lines']] + [text_w(l, SUB_SIZE) for l in n['_sub']] + [0])
            text_h = len(n['_lines']) * LABEL_LH + len(n['_sub']) * SUB_LH
            n['_tw'], n['_th'] = tw, text_h
            if not has_icon:
                n['_w'] = tw + 28
                n['_h'] = text_h + 20
                n['_pad_top'] = 0
                continue
            tile = 10 if (self.T['tile'] or n.get('emphasis')) else 0
            n['_w'] = max(S + 2 * tile, tw + (16 if n.get('emphasis') else 0)) + 8
            below = ICON_GAP + tile + text_h + (6 if n.get('emphasis') else 0)
            n['_pad_top'] = below if self.dir == 'LR' else tile
            n['_h'] = n['_pad_top'] + S + below

    def card_size(self, n, width):
        has_icon = n['_icon']['status'] != 'none'
        tx = CARD_PAD + (CARD_TILE + 12 if has_icon else 0)
        tw = width - tx - CARD_PAD
        n['_title'] = wrap(n.get('label', n['id']), CARD_TITLE, 'semibold', tw)
        desc = n.get('desc', n.get('sublabel'))
        n['_desc'] = wrap(desc, CARD_DESC, 'regular', tw) if desc else []
        th = len(n['_title']) * CARD_TLH + len(n['_desc']) * CARD_DLH
        return max(CARD_TILE + 2 * CARD_PAD, th + 2 * CARD_PAD - 2)

    def header_text(self, g):
        t = g.get('label', '')
        return t.upper() if self.caps else t

    def header_w(self, g):
        t = self.header_text(g)
        w = text_w(t, HEADER_SIZE, 'semibold') + (1.2 * len(t) if self.caps else 0)
        return w + (24 if g['_icon']['status'] != 'none' else 0) + 12

    def gstyle(self, g):
        dark = self.theme_name == 'dark'
        fill, stroke, dash, hcol = GROUP_STYLES[g['style']][1 if dark else 0]
        fill = g.get('fill_dark', fill) if dark else g.get('fill', fill)  # light-mode fills don't carry into dark
        stroke = g.get('stroke', stroke)
        if 'dashed' in g:
            dash = '6 4' if g['dashed'] else None
        if g.get('header_color'):
            hcol = mix(g['header_color'], '#FFFFFF', 0.45) if dark else g['header_color']
        return fill, stroke, dash, hcol

    def _finish_node(self, n, box):
        """Derive icon / target / visual boxes from a node's laid-out box."""
        x0, y0, x1, y1 = box
        n['_box'] = box
        n['_cx'], n['_top'] = (x0 + x1) / 2, y0
        if n['style'] == 'card' or n['_icon']['status'] == 'none':
            n['_ibox'] = n['_vbox'] = n['_tbox'] = box
            return
        it = y0 + n['_pad_top']
        n['_ibox'] = ib = (n['_cx'] - self.S / 2, it, n['_cx'] + self.S / 2, it + self.S)
        tile = 10 if (self.T['tile'] or n.get('emphasis')) else 0
        hw = max(self.S / 2 + tile, n['_tw'] / 2 + 2)
        n['_vbox'] = (n['_cx'] - hw, ib[1] - tile, n['_cx'] + hw, ib[3] + tile + ICON_GAP + n['_th'] + 2)
        if n.get('emphasis'):
            cw = max(self.S + 2 * tile, n['_tw'] + 16)
            n['_card'] = (n['_cx'] - cw / 2, ib[1] - tile, n['_cx'] + cw / 2, ib[3] + tile + ICON_GAP + n['_th'] + 6)
            n['_vbox'] = n['_tbox'] = n['_card']
        else:
            n['_tbox'] = (ib[0] - tile, ib[1] - tile, ib[2] + tile, ib[3] + tile)

    # ---------- grid layout ----------
    def grid_layout(self):
        G = self.spec.get('grid') or {}
        cgap, rgap = float(G.get('col_gap', 48)), float(G.get('row_gap', 36))
        pad, hdr = float(G.get('padding', 16)), float(G.get('header', 30))
        nodes = list(self.nodes.values())
        for n in nodes:
            if 'at' not in n:
                sys.exit(f"layout: grid needs at: [col, row] on node {n['id']}")
            c, r = n['at'][:2]
            cs, rs = (n.get('span') or [1, 1])[:2]
            n['_c'], n['_r'], n['_cs'], n['_rs'] = int(c), int(r), int(cs), int(rs)
            if n['style'] != 'card':  # icon nodes: compact, not padded for LR edges
                tile = 10 if (self.T['tile'] or n.get('emphasis')) else 0
                n['_pad_top'] = tile
                n['_h'] = tile + self.S + ICON_GAP + tile + n['_th'] + 4
        ncol = max(n['_c'] + n['_cs'] for n in nodes)
        nrow = max(n['_r'] + n['_rs'] for n in nodes)
        grng = {}
        for gid in self.groups:
            mem = [self.nodes[i] for i in self._members(gid)]
            if not mem:
                self.warnings.append(f'group {gid} has no nodes; not drawn')
                continue
            grng[gid] = (min(n['_c'] for n in mem), max(n['_c'] + n['_cs'] - 1 for n in mem),
                         min(n['_r'] for n in mem), max(n['_r'] + n['_rs'] - 1 for n in mem))

        def edge_extra(side):
            """Max nesting of group edges on each side of each column/row (per cross position)."""
            size = ncol if side in ('l', 'r') else nrow
            out = [0.0] * size
            for k in range(size):
                best = 0.0
                cross = range(nrow) if side in ('l', 'r') else range(ncol)
                for x in cross:
                    tot = 0.0
                    for c0, c1, r0, r1 in grng.values():
                        if side == 'l' and c0 == k and r0 <= x <= r1:
                            tot += pad
                        elif side == 'r' and c1 == k and r0 <= x <= r1:
                            tot += pad
                        elif side == 't' and r0 == k and c0 <= x <= c1:
                            tot += hdr + pad
                        elif side == 'b' and r1 == k and c0 <= x <= c1:
                            tot += pad
                    best = max(best, tot)
                out[k] = best
            return out
        lx, rx, ty, by = edge_extra('l'), edge_extra('r'), edge_extra('t'), edge_extra('b')

        def positions(sizes, before, after, gap):
            pos, x = [], 0.0
            for k, sz in enumerate(sizes):
                x += before[k]
                pos.append(x)
                x += sz + after[k] + (gap if k < len(sizes) - 1 else 0)
            return pos, x

        colw = [0.0] * ncol
        for n in nodes:
            if n['_cs'] == 1:
                colw[n['_c']] = max(colw[n['_c']], n['_w'])
        colw = [w or CARD_W / 2 for w in colw]
        for _ in range(3):
            colx, W0 = positions(colw, lx, rx, cgap)
            for n in nodes:
                c, cs = n['_c'], n['_cs']
                if cs > 1:
                    avail = colx[c + cs - 1] + colw[c + cs - 1] - colx[c]
                    if avail < n['_w']:
                        colw[c + cs - 1] += n['_w'] - avail
        colx, W0 = positions(colw, lx, rx, cgap)
        for n in nodes:
            c, cs = n['_c'], n['_cs']
            n['_gx'] = (colx[c], colx[c + cs - 1] + colw[c + cs - 1])
            if n['style'] == 'card':
                n['_h'] = self.card_size(n, n['_gx'][1] - n['_gx'][0])
        rowh = [0.0] * nrow
        for n in nodes:
            if n['_rs'] == 1:
                rowh[n['_r']] = max(rowh[n['_r']], n['_h'])
        rowh = [h or 60 for h in rowh]
        rowy, H0 = positions(rowh, ty, by, rgap)
        for n in nodes:
            r, rs = n['_r'], n['_rs']
            gy = (rowy[r], rowy[r + rs - 1] + rowh[r + rs - 1])
            x0, x1 = n['_gx']
            if n['style'] == 'card':
                box = (x0, gy[0], x1, gy[1]) if n.get('stretch', True) else (x0, gy[0], x1, gy[0] + n['_h'])
            else:
                w, h = n['_w'], n['_h']
                cx, cy = (x0 + x1) / 2, (gy[0] + gy[1]) / 2
                box = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
            self._finish_node(n, box)

        def depth(g):
            d = 0
            while g.get('parent'):
                g = self.groups[g['parent']]
                d += 1
            return d
        for g in sorted(self.groups.values(), key=depth, reverse=True):
            if g['id'] not in grng:
                g['_box'] = (0, 0, 0, 0)
                continue
            boxes = [n['_box'] for n in nodes if n.get('group') == g['id']]
            boxes += [k['_box'] for k in self.groups.values() if k.get('parent') == g['id'] and k['id'] in grng]
            ux0, uy0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
            ux1, uy1 = max(b[2] for b in boxes), max(b[3] for b in boxes)
            g['_box'] = (ux0 - pad, uy0 - pad - hdr, ux1 + pad, uy1 + pad)
        for g in self.groups.values():
            if g['id'] not in grng:
                continue
            mem = set(self._members(g['id']))
            for n in nodes:
                if n['id'] not in mem and rect_overlap(n['_box'], g['_box'], -1):
                    self.warnings.append(f"node {n['id']} sits inside group {g['id']}'s box but is not a member; move it")
        self.W0, self.H0 = W0, H0
        for e in self.edges:
            e['_custom'] = True

    # ---------- graphviz ----------
    def _gid(self, x):
        return 'n_' + re.sub(r'[^A-Za-z0-9_]', '_', x)

    def _members(self, ident):
        """All node ids inside a group (recursive), or [ident] for a node."""
        if ident in self.nodes:
            return [ident]
        out = [n['id'] for n in self.nodes.values() if n.get('group') == ident]
        for g in self.groups.values():
            if g.get('parent') == ident:
                out += self._members(g['id'])
        return out

    def _group_anchor(self, gid):
        for n in self.nodes.values():
            if n.get('group') == gid:
                return n['id']
        for g in self.groups.values():
            if g.get('parent') == gid:
                a = self._group_anchor(g['id'])
                if a:
                    return a
        return None

    def build_dot(self):
        mode = {'ortho': 'ortho', 'spline': 'spline', 'polyline': 'polyline'}.get(self.edge_mode, 'ortho')
        label_ws = [text_w(e['label'], 11) + (22 if e.get('step') else 0) + 16 for e in self.edges if e.get('label')]
        ranksep = self.ranksep
        if mode == 'ortho' and label_ws and self.dir == 'LR':
            ranksep = max(ranksep, max(label_ws) + 26)
        L = ['digraph G {',
             f'graph [rankdir={self.dir}, splines={mode}, newrank=true, nodesep={self.nodesep / 72:.3f}, '
             f'ranksep={ranksep / 72:.3f}, pad=0, margin=0, outputorder=edgesfirst];',
             'node [shape=box, fixedsize=true, label="", margin=0];',
             'edge [arrowsize=0.7];']
        kids = {gid: [] for gid in self.groups}
        roots = []
        for g in self.groups.values():
            (kids[g['parent']] if g.get('parent') else roots).append(g['id'])

        def node_line(n):
            return f'{self._gid(n["id"])} [width={n["_w"] / 72:.3f}, height={n["_h"] / 72:.3f}];'

        def emit(gid, ind):
            g = self.groups[gid]
            hw = self.header_w(g)
            pad = int(g.get('padding', 16))
            L.append(f'{ind}subgraph cluster_{self._gid(gid)} {{')
            L.append(f'{ind}  label=<<TABLE BORDER="0" CELLPADDING="0" CELLSPACING="0"><TR><TD FIXEDSIZE="TRUE" WIDTH="{int(hw)}" '
                     f'HEIGHT="{HEADER_H - 8}"></TD></TR></TABLE>>; labeljust=l; labelloc=t; margin={pad};')
            members = [n for n in self.nodes.values() if n.get('group') == gid]
            for n in members:
                L.append(ind + '  ' + node_line(n))
            for k in kids[gid]:
                emit(k, ind + '  ')
            if not members and not kids[gid]:
                L.append(f'{ind}  {self._gid("__empty_" + gid)} [width=1.2, height=0.6, style=invis];')
            L.append(f'{ind}}}')

        for r in roots:
            emit(r, '  ')
        for n in self.nodes.values():
            if not n.get('group'):
                L.append('  ' + node_line(n))
        connected = set()
        for e in self.edges:
            for end in ('from', 'to'):
                connected.update(self._members(e[end]))
        for e in self.edges:
            a, b = e['from'], e['to']
            ga, gb = a in self.groups, b in self.groups
            if ga or gb:
                e['_custom'] = True
                tails, heads = self._members(a), self._members(b)
                pairs = {(t, heads[0]) for t in tails} | {(tails[0], h) for h in heads} if tails and heads else set()
                for t, h in sorted(pairs):
                    if t != h:
                        L.append(f'  {self._gid(t)} -> {self._gid(h)} [style=invis, weight={e.get("weight", 2)}, minlen={e.get("minlen", 1)}];')
                continue
            attrs = [f'eid="{e["i"]}"']
            if e.get('both'):
                attrs.append('dir=both')
            if e.get('constraint') is False:
                attrs.append('constraint=false')
            if e.get('minlen'):
                attrs.append(f'minlen={int(e["minlen"])}')
            if e.get('weight'):
                attrs.append(f'weight={int(e["weight"])}')
            for p in ('tailport', 'headport'):
                if e.get(p):
                    attrs.append(f'{p}={e[p]}')
            if e.get('label') and mode != 'ortho':
                w = text_w(e['label'], 11) + (22 if e.get('step') else 0) + 14
                attrs.append(f'label=<<TABLE BORDER="0" CELLPADDING="0" CELLSPACING="0"><TR><TD FIXEDSIZE="TRUE" WIDTH="{int(w)}" HEIGHT="18"></TD></TR></TABLE>>')
            L.append(f'  {self._gid(a)} -> {self._gid(b)} [{", ".join(attrs)}];')
        ranked = set()
        for grp in self.spec.get('same_rank', []) or []:
            ids = [x for x in grp if x in self.nodes]
            ranked.update(ids)
            if len(ids) > 1:
                L.append('  { rank=same; ' + '; '.join(self._gid(x) for x in ids) + '; }')
        # nodes with no edges sit beside the first connected node of their group (keeps groups side by side)
        for n in self.nodes.values():
            if n['id'] in connected or n['id'] in ranked or not n.get('group'):
                continue
            mates = [m for m in self._members(n['group']) if m in connected]
            if mates:
                L.append(f'  {{ rank=same; {self._gid(mates[0])}; {self._gid(n["id"])}; }}')
        L.append('}')
        return '\n'.join(L)

    def layout(self):
        dot = self.build_dot()
        self.dot_src = dot
        p = subprocess.run(['dot', '-Tjson'], input=dot, capture_output=True, text=True)
        if p.returncode != 0:
            sys.exit('graphviz failed:\n' + p.stderr + '\n' + dot)
        for line in p.stderr.splitlines():
            if 'edge labels' in line or not line.strip():
                continue
            self.warnings.append('graphviz: ' + line.strip())
        g = json.loads(p.stdout)
        bb = [float(x) for x in g['bb'].split(',')]
        self.W0, self.H0 = bb[2] - bb[0], bb[3] - bb[1]
        X = lambda x: float(x) - bb[0]
        Y = lambda y: bb[3] - float(y)
        self._X, self._Y = X, Y
        byname = {}
        for o in g.get('objects', []):
            byname[o['name']] = o
        for n in self.nodes.values():
            o = byname[self._gid(n['id'])]
            cx, cy = [float(v) for v in o['pos'].split(',')]
            w, h = float(o['width']) * 72, float(o['height']) * 72
            self._finish_node(n, (X(cx) - w / 2, Y(cy) - h / 2, X(cx) + w / 2, Y(cy) + h / 2))
        for gid, gr in self.groups.items():
            o = byname.get('cluster_' + self._gid(gid))
            if not o:
                self.warnings.append(f'group {gid} not laid out')
                gr['_box'] = (0, 0, 0, 0)
                continue
            x0, y0, x1, y1 = [float(v) for v in o['bb'].split(',')]
            gr['_box'] = (X(x0), Y(y1), X(x1), Y(y0))
        # edges
        for ge in g.get('edges', []):
            if 'eid' not in ge:
                continue
            e = self.edges[int(ge['eid'])]
            e['_pos'] = ge.get('pos', '')
            e['_lp'] = ge.get('lp')

    # ---------- edge geometry ----------
    def _parse_pos(self, pos):
        s = e_ = None
        pts = []
        for tok in pos.split():
            if tok.startswith('e,'):
                x, y = tok[2:].split(',')
                e_ = (self._X(x), self._Y(y))
            elif tok.startswith('s,'):
                x, y = tok[2:].split(',')
                s = (self._X(x), self._Y(y))
            else:
                x, y = tok.split(',')
                pts.append((self._X(x), self._Y(y)))
        return s, pts, e_

    def _snap_candidates(self, pts, n, at_end):
        """Candidate routes (best first) whose end touches the icon instead of the node's label box."""
        if n['_icon']['status'] == 'none' or n['style'] == 'card' or len(pts) < 2:
            return []
        if not at_end:
            return [list(reversed(c)) for c in self._snap_candidates(list(reversed(pts)), n, True)]
        ib = n['_tbox']
        gap = 3
        icx, icy = (n['_ibox'][0] + n['_ibox'][2]) / 2, (n['_ibox'][1] + n['_ibox'][3]) / 2
        in_band_y = lambda y: ib[1] - 2 <= y <= ib[3] + 2
        in_band_x = lambda x: ib[0] - 2 <= x <= ib[2] + 2
        out = []

        def finish_h(c):
            p, q = c[-1], c[-2]
            nx = ib[0] - gap if q[0] < p[0] else ib[2] + gap
            if (q[0] < p[0] and q[0] < nx) or (q[0] > p[0] and q[0] > nx):
                c[-1] = (nx, p[1])
            return c

        p, q = pts[-1], pts[-2]
        if abs(p[1] - q[1]) < 1:  # horizontal end segment
            if in_band_y(p[1]):
                out.append(finish_h(list(pts)))
            else:
                if len(pts) >= 3 and abs(pts[-3][0] - q[0]) < 1:  # slide segment onto the icon centre line
                    c = list(pts)
                    c[-1], c[-2] = (p[0], icy), (q[0], icy)
                    out.append(finish_h(c))
                if p[1] < ib[1]:  # L: run to the icon column, then drop onto its top
                    c = list(pts[:-1]) + [(icx, p[1]), (icx, ib[1] - gap)]
                    out.append(dedupe(c))
        elif abs(p[0] - q[0]) < 1:  # vertical end segment
            if in_band_x(p[0]):
                if q[1] < p[1]:
                    c = list(pts)
                    if q[1] < ib[1] - gap:
                        c[-1] = (p[0], ib[1] - gap)
                    out.append(c)
            else:
                if len(pts) >= 3 and abs(pts[-3][1] - q[1]) < 1 and q[1] < p[1]:  # slide onto icon centre column
                    c = list(pts)
                    c[-1], c[-2] = (icx, ib[1] - gap), (icx, q[1])
                    out.append(c)
                # L: continue to the icon's centre line, then turn into its side
                side = ib[0] - gap if p[0] < icx else ib[2] + gap
                c = list(pts[:-1]) + [(p[0], icy), (side, icy)]
                out.append(dedupe(c))
        return out

    def _route_hits(self, pts, skip):
        for a, b in zip(pts, pts[1:]):
            seg = (min(a[0], b[0]) - 0.5, min(a[1], b[1]) - 0.5, max(a[0], b[0]) + 0.5, max(a[1], b[1]) + 0.5)
            for n in self.nodes.values():
                if n['id'] in skip:
                    continue
                vb = n['_vbox']
                if rect_overlap(seg, (vb[0] + 1, vb[1] + 1, vb[2] - 1, vb[3] - 1)):
                    return True
        return False

    def _box_of(self, ident, for_icon=True):
        if ident in self.groups:
            return self.groups[ident]['_box']
        n = self.nodes[ident]
        if n['_icon']['status'] == 'none':
            return n['_box']
        b = n['_tbox']
        return (b[0] - 3, b[1] - 3, b[2] + 3, b[3] + 3)

    def _connect(self, A, B):
        ax0, ay0, ax1, ay1 = A
        bx0, by0, bx1, by1 = B
        acx, acy, bcx, bcy = (ax0 + ax1) / 2, (ay0 + ay1) / 2, (bx0 + bx1) / 2, (by0 + by1) / 2
        if bx0 >= ax1 or bx1 <= ax0:
            right = bx0 >= ax1
            sx, ex = (ax1, bx0) if right else (ax0, bx1)
            lo, hi = max(ay0, by0), min(ay1, by1)
            if hi - lo > 8:
                y = (lo + hi) / 2
                return [(sx, y), (ex, y)]
            mx = (sx + ex) / 2
            return [(sx, acy), (mx, acy), (mx, bcy), (ex, bcy)]
        if by0 >= ay1 or by1 <= ay0:
            down = by0 >= ay1
            sy, ey = (ay1, by0) if down else (ay0, by1)
            lo, hi = max(ax0, bx0), min(ax1, bx1)
            if hi - lo > 8:
                x = (lo + hi) / 2
                return [(x, sy), (x, ey)]
            my = (sy + ey) / 2
            return [(acx, sy), (acx, my), (bcx, my), (bcx, ey)]
        return None

    def _connect_candidates(self, A, B):
        cands = []
        c = self._connect(A, B)
        if c:
            cands.append(c)
        ax0, ay0, ax1, ay1 = A
        bx0, by0, bx1, by1 = B
        acx, acy, bcx, bcy = (ax0 + ax1) / 2, (ay0 + ay1) / 2, (bx0 + bx1) / 2, (by0 + by1) / 2
        if bx0 >= ax1 or bx1 <= ax0:  # side by side: L-shapes
            right = bx0 >= ax1
            sx, ex = (ax1, bx0) if right else (ax0, bx1)
            if not (by0 <= acy <= by1):
                cands.append([(sx, acy), (bcx, acy), (bcx, by0 if bcy > acy else by1)])
            if not (ay0 <= bcy <= ay1):
                cands.append([(acx, ay1 if bcy > acy else ay0), (acx, bcy), (ex, bcy)])
        if by0 >= ay1 or by1 <= ay0:  # stacked: L-shapes
            down = by0 >= ay1
            sy, ey = (ay1, by0) if down else (ay0, by1)
            if not (bx0 <= acx <= bx1):
                cands.append([(acx, sy), (acx, bcy), (bx0 if bcx > acx else bx1, bcy)])
            if not (ax0 <= bcx <= ax1):
                cands.append([(ax1 if bcx > acx else ax0, acy), (bcx, acy), (bcx, ey)])
        return cands

    def _channel_route(self, A, B, skip):
        """Fewest-bend orthogonal route from box A to box B around node boxes (Dijkstra on a sparse grid)."""
        import heapq
        PAD = 12
        obst = []
        for n in self.nodes.values():
            if n['id'] in skip:
                continue
            b = n['_vbox'] if n['style'] != 'card' else n['_box']
            obst.append((b[0] - PAD, b[1] - PAD, b[2] + PAD, b[3] + PAD))
        for n in self.nodes.values():  # step pills on card edges
            if n.get('steps'):
                pw = self._node_pill_w(n)
                obst.append((n['_box'][2] - 10 - pw - 6, n['_box'][1] - 17, n['_box'][2] - 4, n['_box'][1] + 1))
        for g in self.groups.values():  # group header text
            b = g['_box']
            if b[2] > b[0]:
                obst.append((b[0] + 4, b[1] + 2, b[0] + self.header_w(g) + 6, b[1] + 28))
        hard = [A, B]  # endpoints: their interior is off limits too

        def blocked(p, q):
            x0, x1 = sorted((p[0], q[0]))
            y0, y1 = sorted((p[1], q[1]))
            for o in obst:
                if x0 < o[2] and x1 > o[0] and y0 < o[3] and y1 > o[1]:
                    return True
            for o in hard:
                if x0 < o[2] - 0.5 and x1 > o[0] + 0.5 and y0 < o[3] - 0.5 and y1 > o[1] + 0.5:
                    return True
            return False
        acx, acy, bcx, bcy = (A[0] + A[2]) / 2, (A[1] + A[3]) / 2, (B[0] + B[2]) / 2, (B[1] + B[3]) / 2
        xs, ys = {acx, bcx, A[0], A[2], B[0], B[2], -30.0, self.W0 + 30}, {acy, bcy, A[1], A[3], B[1], B[3], -30.0, self.H0 + 30}
        for o in obst:
            xs.update((o[0], o[2]))
            ys.update((o[1], o[3]))
        # straight-line ports where the boxes overlap
        lo, hi = max(A[1], B[1]), min(A[3], B[3])
        if hi - lo > 8:
            ys.add((lo + hi) / 2)
        lo, hi = max(A[0], B[0]), min(A[2], B[2])
        if hi - lo > 8:
            xs.add((lo + hi) / 2)
        xs, ys = sorted(xs), sorted(ys)
        mids_x = [(a + b) / 2 for a, b in zip(xs, xs[1:])]
        mids_y = [(a + b) / 2 for a, b in zip(ys, ys[1:])]
        hug_x, hug_y = set(xs) - {acx, bcx}, set(ys) - {acy, bcy}  # lines along obstacle edges: allowed, but cost more
        xs, ys = sorted(set(xs) | set(mids_x)), sorted(set(ys) | set(mids_y))

        def ports(box, outward):
            x0, y0, x1, y1 = box
            out = []
            for y in ys:
                if y0 + 4 <= y <= y1 - 4:
                    out += [((x0, y), (-1, 0)), ((x1, y), (1, 0))]
            for x in xs:
                if x0 + 4 <= x <= x1 - 4:
                    out += [((x, y0), (0, -1)), ((x, y1), (0, 1))]
            return out
        starts = ports(A, True)
        ends = {p: d for p, d in ports(B, False)}
        BEND = 70.0

        def centre_bias(p, box):  # prefer ports near the middle of a side
            cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
            return 0.15 * (abs(p[0] - cx) + abs(p[1] - cy))
        heap, best = [], {}
        for p, d in starts:
            c = centre_bias(p, A)
            heapq.heappush(heap, (c, p, d, (p,)))
        xi = {x: i for i, x in enumerate(xs)}
        yi = {y: i for i, y in enumerate(ys)}
        while heap:
            cost, p, d, path = heapq.heappop(heap)
            if best.get((p, d), 1e18) <= cost:
                continue
            best[(p, d)] = cost
            if p in ends and len(path) > 1 and (d[0] == -ends[p][0] and d[1] == -ends[p][1]):
                return dedupe(list(path))
            for nd in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                if nd == (-d[0], -d[1]):
                    continue
                if len(path) == 1 and nd != d:
                    continue  # leave the start box perpendicular
                if nd[0]:
                    k = xi.get(p[0])
                    if k is None or not (0 <= k + nd[0] < len(xs)):
                        continue
                    q = (xs[k + nd[0]], p[1])
                else:
                    k = yi.get(p[1])
                    if k is None or not (0 <= k + nd[1] < len(ys)):
                        continue
                    q = (p[0], ys[k + nd[1]])
                if blocked(p, q):
                    continue
                L = math.dist(p, q)
                hug = (nd[0] and p[1] in hug_y) or (nd[1] and p[0] in hug_x)
                nc = cost + L * (1.6 if hug else 1.0) + (BEND if nd != d else 0)
                if q in ends:
                    nc += centre_bias(q, B)
                if best.get((q, nd), 1e18) <= nc:
                    continue
                heapq.heappush(heap, (nc, q, nd, path + (q,)))
        return None

    def _route_custom(self, e, offset=0.0):
        A, B = self._box_of(e['from']), self._box_of(e['to'])
        skip = set(self._members(e['from'])) | set(self._members(e['to']))
        if self.layout_mode == 'grid':
            r = self._channel_route(A, B, skip)
            if r and offset and len(r) == 2:
                (x0, y0), (x1, y1) = r
                r = [(x0, y0 + offset), (x1, y1 + offset)] if abs(y0 - y1) < 1 else [(x0 + offset, y0), (x1 + offset, y1)]
            if r:
                return r
        first = None
        for c in self._connect_candidates(A, B):
            if offset and len(c) == 2:
                (x0, y0), (x1, y1) = c
                c = [(x0, y0 + offset), (x1, y1 + offset)] if abs(y0 - y1) < 1 else [(x0 + offset, y0), (x1 + offset, y1)]
            first = first or c
            if not self._route_hits(c, skip):
                return c
        if first:
            self.warnings.append(f"edge {e['from']}->{e['to']}: no clear route; it crosses another node. Adjust at:/span")
        return first

    def build_edges(self):
        pairs = {}
        for e in self.edges:
            pairs.setdefault(frozenset((e['from'], e['to'])), []).append(e)
        for es in pairs.values():
            for k, e in enumerate(es):
                e['_offset'] = (k - (len(es) - 1) / 2) * 24
        for e in self.edges:
            e['_bezier'] = None
            if e.get('_custom'):
                pts = self._route_custom(e, e['_offset'])
                if not pts:
                    self.warnings.append(f"edge {e['from']}->{e['to']}: endpoints overlap (nested?), not drawn")
                    e['_pts'] = None
                    continue
                e['_pts'] = pts
                e['_start_arrow'] = bool(e.get('both'))
                continue
            if not e.get('_pos'):
                self.warnings.append(f"edge {e['from']}->{e['to']}: no route from graphviz")
                e['_pts'] = None
                continue
            s, pts, tip = self._parse_pos(e['_pos'])
            if self.edge_mode == 'ortho':
                verts = pts[0::3] if len(pts) >= 4 else pts
                if pts and verts[-1] != pts[-1]:
                    verts.append(pts[-1])
                full = ([s] if s else []) + verts + ([tip] if tip else [])
                full = dedupe(full)
                skip = {e['from'], e['to']}
                for nid, at_end in ((e['to'], True), (e['from'], False)):
                    for trial in self._snap_candidates(list(full), self.nodes[nid], at_end):
                        if len(trial) >= 2 and not self._route_hits(trial, skip):
                            full = trial
                            break
                e['_pts'] = full
            else:
                e['_bezier'] = (s, pts, tip)
                e['_pts'] = dedupe(([s] if s else []) + pts[0::3] + ([tip] if tip else []))
            e['_start_arrow'] = bool(e.get('both'))

    # ---------- edge labels ----------
    def _pill(self, e):
        txt = e.get('label') or ''
        step = e.get('step')
        sw = 0
        if step:
            sw = 20 if len(str(step)) <= 2 else text_w(str(step), 11, 'semibold') + 12
        w = (text_w(txt, 11) + 12 if txt else 0) + sw + (4 if step and txt else 0)
        if step and not txt:
            w = sw
        return w, 20

    def place_labels(self):
        obstacles = []
        for n in self.nodes.values():
            obstacles.append(('node', n['_box']))
            if n.get('steps'):
                pw = self._node_pill_w(n)
                obstacles.append(('node', (n['_box'][2] - 10 - pw, n['_box'][1] - 11, n['_box'][2] - 10, n['_box'][1] + 11)))
        for g in self.groups.values():
            b = g['_box']
            obstacles.append(('header', (b[0], b[1], b[0] + self.header_w(g) + 10, b[1] + HEADER_H)))
        for g in self.groups.values():
            b = g['_box']
            for side in ((b[0], b[1] - 1, b[2], b[1] + 1), (b[0], b[3] - 1, b[2], b[3] + 1),
                         (b[0] - 1, b[1], b[0] + 1, b[3]), (b[2] - 1, b[1], b[2] + 1, b[3])):
                obstacles.append(('border', side))
        placed = []
        segs_by_edge = {e['i']: list(zip(e['_pts'], e['_pts'][1:])) for e in self.edges if e.get('_pts')}

        def shared(a, b, me):
            for i, segs in segs_by_edge.items():
                if i == me:
                    continue
                for p, q in segs:
                    if abs(a[1] - b[1]) < 1 and abs(p[1] - q[1]) < 1 and abs(a[1] - p[1]) < 1:
                        if min(max(a[0], b[0]), max(p[0], q[0])) - max(min(a[0], b[0]), min(p[0], q[0])) > 4:
                            return True
                    if abs(a[0] - b[0]) < 1 and abs(p[0] - q[0]) < 1 and abs(a[0] - p[0]) < 1:
                        if min(max(a[1], b[1]), max(p[1], q[1])) - max(min(a[1], b[1]), min(p[1], q[1])) > 4:
                            return True
            return False
        for e in self.edges:
            e['_label_box'] = None
            if not e.get('_pts') or not (e.get('label') or e.get('step')):
                continue
            w, h = self._pill(e)
            if self.edge_mode != 'ortho' and e.get('_lp') and not e.get('_custom'):
                x, y = [float(v) for v in e['_lp'].split(',')]
                cx, cy = self._X(x), self._Y(y)
                e['_label_box'] = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
                placed.append(e['_label_box'])
                continue
            pts = e['_pts']
            segs = sorted(((math.dist(pts[i], pts[i + 1]), i) for i in range(len(pts) - 1)), reverse=True)[:4]
            best, best_score = None, None
            for rank, (L_, i) in enumerate(segs):
                a, b = pts[i], pts[i + 1]
                horiz = abs(a[1] - b[1]) < 1
                need = (w if horiz else h) + 14
                for t in (0.5, 0.38, 0.62, 0.28, 0.72):
                    cx, cy = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
                    box = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
                    score = rank * 2 + abs(t - 0.5) * 4 + (0 if L_ >= need else 40) + (30 if shared(a, b, e['i']) else 0)
                    for kind, ob in obstacles:
                        if rect_overlap(box, ob, 2):
                            score += {'node': 200, 'header': 60, 'border': 25}[kind]
                    for pb in placed:
                        if rect_overlap(box, pb, 3):
                            score += 150
                    if best_score is None or score < best_score:
                        best, best_score = box, score
                    if score < 3:
                        break
                if best_score is not None and best_score < 3:
                    break
            serious = best and (any(rect_overlap(best, ob, 2) for kind, ob in obstacles if kind != 'border')
                                or any(rect_overlap(best, pb, 3) for pb in placed))
            if serious:
                self.warnings.append(f"label '{e.get('label') or e.get('step')}' on {e['from']}->{e['to']} overlaps something; "
                                     'consider shorter label, more spacing, or edges_style: spline')
            e['_label_box'] = best
            placed.append(best)

    # ---------- canvas ----------
    def _norm_steps(self):
        out = []
        for i, st in enumerate(self.spec.get('steps') or []):
            st = {'text': st} if isinstance(st, str) else dict(st)
            st.setdefault('n', i + 1)
            out.append(st)
        return out

    def _step_lines(self, st, maxw):
        T = self.T
        risk = (self.roles.get('risk') or {}).get('color', '#C5221F')
        toks = [(w, 'semibold', T['text']) for w in str(st.get('title', '')).split()]
        toks += [(w, 'regular', T['sub'] if st.get('title') else T['text']) for w in str(st.get('text', '')).split()]
        lines = wrap_tokens(toks, STEP_SIZE, maxw) if toks else []
        if st.get('stops'):
            lines += wrap_tokens([(w, 'semibold', risk) for w in ('Stops: ' + str(st['stops'])).split()], STEP_SIZE, maxw)
        if st.get('note'):
            lines += wrap_tokens([(w, 'semibold', T['text']) for w in str(st['note']).split()], STEP_SIZE, maxw)
        return lines

    def compose(self):
        T = self.T
        W, H, _ = PRESETS[self.preset]
        m = 48 if self.layout_mode == 'grid' and self.preset != 'auto' else (56 if self.preset != 'auto' else 40)
        title, subtitle = self.spec.get('title'), self.spec.get('subtitle')
        tsize = 34 if self.preset in ('deck', 'linkedin') else 28
        ssize = 18 if self.preset in ('deck', 'linkedin') else 16
        self.title_block = []
        y = m
        if title:
            y += tsize
            self.title_block.append(('title', title, tsize, y))
            y += 10
        if subtitle:
            y += ssize
            self.title_block.append(('subtitle', subtitle, ssize, y))
        self.byline = self.spec.get('byline')
        self.byline_y = (self.title_block[0][3] if self.title_block else m + 14)
        top = y + (30 if (title or subtitle) else 0)
        canvas_w = W or max(self.W0 + 2 * m, 900)
        steps = self._norm_steps()
        n = len(steps)
        cols = 1 if canvas_w < 1000 or n <= 2 else (3 if n > 6 and canvas_w >= 1500 else 2)
        colw = (canvas_w - 2 * m - (cols - 1) * 40) / cols
        for st in steps:
            st['_lines'] = self._step_lines(st, colw - 36)
        rows = math.ceil(n / cols) if n else 0
        col_items = [steps[c * rows:(c + 1) * rows] for c in range(cols)] if n else []
        steps_title = self.spec.get('steps_title')
        steps_h = 0
        if steps:
            steps_h = (34 if steps_title else 8) + max(sum(len(st['_lines']) * STEP_LH + 14 for st in ci) for ci in col_items if ci)
        roles_h = 34 if self.roles and self.spec.get('roles_legend', True) else 0
        legend = self.spec.get('legend') or []
        legend_h = 30 if legend else 0
        footer = self.spec.get('footer')
        foot_h = 24 if footer else 0
        gap = 34 if steps_h else (24 if (roles_h or legend_h or foot_h) else 0)
        tail = roles_h + legend_h + foot_h
        if W is None:
            s = float(self.spec.get('scale', 1.0))
            H = top + self.H0 * s + gap + steps_h + tail + m
            W = canvas_w
            ox, oy = (W - self.W0 * s) / 2, top
        else:
            availW, availH = W - 2 * m, H - top - gap - steps_h - tail - m
            s = min(availW / self.W0, availH / self.H0, float(self.spec.get('max_scale', 1.5)))
            ox = (W - self.W0 * s) / 2
            block = self.H0 * s + gap + steps_h
            oy = top + max(0, (H - top - tail - m - block) / 2)
        self.W, self.H, self.m, self.s, self.ox, self.oy = W, H, m, s, ox, oy
        smallest = min([CARD_DESC if nd['style'] == 'card' else LABEL_SIZE for nd in self.nodes.values()] + [LABEL_SIZE])
        self.smallest_px = s * smallest
        if s * smallest < 9.5:
            self.warnings.append(f'diagram is dense for preset {self.preset}: smallest text renders at {s * smallest:.1f}px. '
                                 'Split it, change the layout, or use preset auto.')
        self.legend_items, self.legend_cols, self.legend_colw = col_items, cols, colw
        self.steps_title = steps_title
        self.legend_top = oy + self.H0 * s + gap
        self.footer = footer
        self.legend_lines = legend
        y = H - m
        self.footer_y = y if footer else None
        y -= foot_h
        self.legend_y = y - 6 if legend else None
        y -= legend_h
        self.roles_y = y - 8 if roles_h else None

    # ---------- SVG ----------
    def color(self, c):
        if not c or c == 'default':
            return self.T['edge']
        if c in ('accent', 'muted'):
            return self.T[c]
        return c

    def _depth(self, g):
        d = 0
        while g.get('parent'):
            g = self.groups[g['parent']]
            d += 1
        return d

    def _tspans(self, line, x, y, size):
        """One line of (word, weight, colour) tokens -> one <text>; the renderer positions the runs itself."""
        runs = []
        for w, wt, col in line:
            if runs and runs[-1][1] == wt and runs[-1][2] == col:
                runs[-1][0].append(w)
            else:
                runs.append([[w], wt, col])
        parts = []
        for k, (words, wt, col) in enumerate(runs):
            t = (' ' if k else '') + ' '.join(words)
            fw = ' font-weight="600"' if wt == 'semibold' else ''
            parts.append(f'<tspan fill="{col}"{fw}>{esc(t)}</tspan>')
        return f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" xml:space="preserve">' + ''.join(parts) + '</text>'

    def _badge(self, cx, cy, num, r=9, size=11):
        t = str(num)
        if len(t) > 2:  # pill for "2 · 4" style badges; cx is the left anchor + r
            w = text_w(t, size, 'semibold') + 12
            return (f'<rect x="{cx - r:.1f}" y="{cy - r:.1f}" width="{w:.1f}" height="{2 * r}" rx="{r}" fill="{self.step_bg}"/>'
                    f'<text x="{cx - r + w / 2:.1f}" y="{cy + size * 0.36:.1f}" font-size="{size}" font-weight="600" fill="{self.step_fg}" '
                    f'text-anchor="middle">{esc(t)}</text>')
        return (f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r}" fill="{self.step_bg}"/>'
                f'<text x="{cx:.1f}" y="{cy + size * 0.36:.1f}" font-size="{size}" font-weight="600" fill="{self.step_fg}" '
                f'text-anchor="middle">{esc(num)}</text>')

    def _node_pill_w(self, n):
        return text_w(' · '.join(str(x) for x in n['steps']), 12, 'semibold') + 20

    def svg(self):
        T = self.T
        out = [f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{self.W:.0f}" '
               f'height="{self.H:.0f}" viewBox="0 0 {self.W:.0f} {self.H:.0f}" font-family="{esc(FONT_FAMILY)}">']
        colors = {self.color(e.get('color')) for e in self.edges} | {T['edge']}
        out.append('<defs>')
        for c in colors:
            cid = c.strip('#')
            out.append(f'<marker id="ae{cid}" viewBox="0 0 10 10" refX="9" refY="5" markerUnits="userSpaceOnUse" markerWidth="11" '
                       f'markerHeight="11" orient="auto"><path d="M0,0.8 L10,5 L0,9.2 z" fill="{c}"/></marker>')
            out.append(f'<marker id="as{cid}" viewBox="0 0 10 10" refX="1" refY="5" markerUnits="userSpaceOnUse" markerWidth="11" '
                       f'markerHeight="11" orient="auto"><path d="M10,0.8 L0,5 L10,9.2 z" fill="{c}"/></marker>')
        out.append('</defs>')
        if not self.transparent:
            out.append(f'<rect width="100%" height="100%" fill="{T["bg"]}"/>')
        for kind, txt, size, y in self.title_block:
            if kind == 'title':
                out.append(f'<text x="{self.m}" y="{y}" font-size="{size}" font-weight="600" fill="{T["text"]}">{esc(txt)}</text>')
            else:
                out.append(f'<text x="{self.m}" y="{y}" font-size="{size}" fill="{T["sub"]}">{esc(txt)}</text>')
        if self.byline:
            out.append(f'<text x="{self.W - self.m:.1f}" y="{self.byline_y}" font-size="14" fill="{T["sub"]}" text-anchor="end">{esc(self.byline)}</text>')
        out.append(f'<g transform="translate({self.ox:.1f},{self.oy:.1f}) scale({self.s:.4f})">')
        groups = sorted(self.groups.values(), key=self._depth)
        for g in groups:
            x0, y0, x1, y1 = g['_box']
            if x1 <= x0:
                continue
            fill, stroke, dash, hcol = self.gstyle(g)
            dash_attr = f' stroke-dasharray="{dash}"' if dash else ''
            out.append(f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{x1 - x0:.1f}" height="{y1 - y0:.1f}" rx="12" fill="{fill}" '
                       f'stroke="{stroke}" stroke-width="1.4"{dash_attr}/>')
        for e in self.edges:
            if not e.get('_pts'):
                continue
            c = self.color(e.get('color'))
            cid = c.strip('#')
            dash = {'dashed': ' stroke-dasharray="7 5"', 'dotted': ' stroke-dasharray="2 4"'}.get(e.get('style', 'solid'), '')
            if e.get('_bezier') and self.edge_mode != 'ortho':
                s0, pts, tip = e['_bezier']
                d = (f'M{s0[0]:.1f},{s0[1]:.1f} L' if s0 else 'M') + f'{pts[0][0]:.1f},{pts[0][1]:.1f}'
                for k in range(1, len(pts) - 2, 3):
                    d += ' C' + ' '.join(f'{p[0]:.1f},{p[1]:.1f}' for p in pts[k:k + 3])
                if tip:
                    d += f' L{tip[0]:.1f},{tip[1]:.1f}'
            else:
                d = rounded_path(e['_pts'])
            ms = f' marker-start="url(#as{cid})"' if e.get('_start_arrow') else ''
            out.append(f'<path d="{d}" fill="none" stroke="{c}" stroke-width="1.6" stroke-linejoin="round"{dash} '
                       f'marker-end="url(#ae{cid})"{ms}/>')
        for e in self.edges:
            b = e.get('_label_box')
            if not b:
                continue
            x0, y0, x1, y1 = b
            cy = (y0 + y1) / 2
            if e.get('label'):
                out.append(f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{x1 - x0:.1f}" height="{y1 - y0:.1f}" rx="10" fill="{T["pill_bg"]}" '
                           f'stroke="{T["card_stroke"]}" stroke-width="0.8"/>')
            tx = x0 + 6
            if e.get('step'):
                out.append(self._badge(x0 + 10, cy, e['step']))
                st = str(e['step'])
                tx = x0 + (24 if len(st) <= 2 else text_w(st, 11, 'semibold') + 16)
            if e.get('label'):
                out.append(f'<text x="{tx:.1f}" y="{cy + 3.8:.1f}" font-size="11" fill="{T["sub"]}">{esc(e["label"])}</text>')
        for g in groups:  # headers over edges, on a patch of the group's own fill
            x0, y0, x1, y1 = g['_box']
            if x1 <= x0:
                continue
            fill, stroke, dash, hcol = self.gstyle(g)
            under, anc = fill, g
            while under == 'none':
                anc = self.groups.get(anc.get('parent')) if anc.get('parent') else None
                under = self.gstyle(anc)[0] if anc else ('none' if self.transparent else T['bg'])
            if under != 'none':
                out.append(f'<rect x="{x0 + 7:.1f}" y="{y0 + 5:.1f}" width="{self.header_w(g) - 2:.1f}" height="22" rx="5" fill="{under}"/>')
            hx = x0 + 12
            if g['_icon']['status'] != 'none':
                uri = icon_data_uri(g['_icon']['path'], stroke_color=hcol if g['_icon'].get('mono') == 'stroke' else None)
                out.append(f'<image x="{hx:.1f}" y="{y0 + 7:.1f}" width="18" height="18" href="{uri}" xlink:href="{uri}" '
                           'preserveAspectRatio="xMidYMid meet"/>')
                hx += 24
            ls = ' letter-spacing="1.2"' if self.caps else ''
            out.append(f'<text x="{hx:.1f}" y="{y0 + 21:.1f}" font-size="{HEADER_SIZE}" font-weight="600" fill="{hcol}"{ls}>'
                       f'{esc(self.header_text(g))}</text>')
        for n in self.nodes.values():
            out.extend(self._svg_card(n) if n['style'] == 'card' else self._svg_node(n))
            if n.get('steps'):
                pw = self._node_pill_w(n)
                px1 = n['_box'][2] - 10
                py = n['_box'][1]
                txt = ' · '.join(str(x) for x in n['steps'])
                out.append(f'<rect x="{px1 - pw:.1f}" y="{py - 11:.1f}" width="{pw:.1f}" height="22" rx="11" fill="{self.step_bg}"/>')
                out.append(f'<text x="{px1 - pw / 2:.1f}" y="{py + 4.3:.1f}" font-size="12" font-weight="600" fill="{self.step_fg}" '
                           f'text-anchor="middle">{esc(txt)}</text>')
        out.append('</g>')
        # numbered steps
        if self.legend_items:
            y0 = self.legend_top
            if self.steps_title:
                t = self.steps_title.upper()
                out.append(f'<text x="{self.m}" y="{y0 + 12:.1f}" font-size="13" font-weight="600" fill="{T["sub"]}" letter-spacing="1.3">{esc(t)}</text>')
                y0 += 34
            else:
                y0 += 8
            for ci, col in enumerate(self.legend_items):
                x = self.m + ci * (self.legend_colw + 40)
                y = y0 + 14
                for st in col:
                    out.append(self._badge(x + 11, y - 5, st['n'], r=11, size=12))
                    for li, ln in enumerate(st['_lines']):
                        out.append(self._tspans(ln, x + 32, y + li * STEP_LH, STEP_SIZE))
                    y += len(st['_lines']) * STEP_LH + 14
        if self.roles_y is not None:
            x = self.m
            for rid, r in self.roles.items():
                out.append(f'<rect x="{x}" y="{self.roles_y - 12:.1f}" width="15" height="15" rx="3" fill="{r.get("color", "#64748B")}"/>')
                lab = r.get('label', rid)
                out.append(f'<text x="{x + 23}" y="{self.roles_y:.1f}" font-size="14.5" fill="{T["text"]}">{esc(lab)}</text>')
                x += 23 + text_w(lab, 14.5) + 48
        if self.legend_y is not None:
            x = self.m
            y = self.legend_y
            for item in self.legend_lines:
                dash = {'dashed': ' stroke-dasharray="7 5"', 'dotted': ' stroke-dasharray="2 4"'}.get(item.get('style', 'solid'), '')
                c = self.color(item.get('color'))
                out.append(f'<line x1="{x}" y1="{y - 4}" x2="{x + 36}" y2="{y - 4}" stroke="{c}" stroke-width="1.6"{dash} marker-end="url(#ae{c.strip("#")})"/>')
                out.append(f'<text x="{x + 46}" y="{y}" font-size="13" fill="{T["sub"]}">{esc(item.get("text", ""))}</text>')
                x += 46 + text_w(item.get('text', ''), 13) + 36
        if self.footer_y is not None:
            out.append(f'<text x="{self.m}" y="{self.footer_y:.1f}" font-size="12" fill="{T["sub"]}">{esc(self.footer)}</text>')
        out.append('</svg>')
        return '\n'.join(out)

    def _card_tile(self, n):
        """Icon tile colours for a card: role tint in light theme, light tile in dark theme."""
        role = self.roles.get(n.get('role')) if n.get('role') else None
        rc = role.get('color') if role else None
        if self.theme_name == 'dark':
            return '#F1F5F9', (rc or '#475569'), rc
        return (mix(rc, '#FFFFFF', 0.9) if rc else '#F3F4F6'), (mix(rc, '#FFFFFF', 0.45) if rc else '#D1D5DB'), rc

    def _svg_card(self, n):
        T = self.T
        o = []
        x0, y0, x1, y1 = n['_box']
        em = n.get('emphasis')
        o.append(f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{x1 - x0:.1f}" height="{y1 - y0:.1f}" rx="10" fill="{T["card_fill"]}" '
                 f'stroke="{T["accent"] if em else T["card_stroke"]}" stroke-width="{1.8 if em else 1.2}"/>')
        has_icon = n['_icon']['status'] != 'none'
        tx = x0 + CARD_PAD
        if has_icon:
            fill, stroke, rc = self._card_tile(n)
            ix, iy = x0 + CARD_PAD, (y0 + y1) / 2 - CARD_TILE / 2
            o.append(f'<rect x="{ix:.1f}" y="{iy:.1f}" width="{CARD_TILE}" height="{CARD_TILE}" rx="9" fill="{fill}" stroke="{stroke}" stroke-width="1.1"/>')
            ic = n['_icon']
            mono = ic.get('mono') == 'stroke'
            uri = icon_data_uri(ic['path'], stroke_color=(rc or T['generic']) if mono else None)
            inset = 9 if mono else 8
            o.append(f'<image x="{ix + inset:.1f}" y="{iy + inset:.1f}" width="{CARD_TILE - 2 * inset}" height="{CARD_TILE - 2 * inset}" '
                     f'href="{uri}" xlink:href="{uri}" preserveAspectRatio="xMidYMid meet"/>')
            if ic.get('badge_path'):
                r = 8.5
                bx, by = ix + CARD_TILE - 2, iy + CARD_TILE - 2
                buri = icon_data_uri(ic['badge_path'])
                o.append(f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="{r}" fill="#FFFFFF" stroke="#CBD5E1" stroke-width="1"/>')
                o.append(f'<image x="{bx - 5.5:.1f}" y="{by - 5.5:.1f}" width="11" height="11" href="{buri}" xlink:href="{buri}" '
                         'preserveAspectRatio="xMidYMid meet"/>')
            tx = ix + CARD_TILE + 12
        th = len(n['_title']) * CARD_TLH + len(n['_desc']) * CARD_DLH
        y = (y0 + y1) / 2 - th / 2 + 15
        for ln in n['_title']:
            o.append(f'<text x="{tx:.1f}" y="{y:.1f}" font-size="{CARD_TITLE}" font-weight="600" fill="{T["text"]}">{esc(ln)}</text>')
            y += CARD_TLH
        y -= 2
        for ln in n['_desc']:
            o.append(f'<text x="{tx:.1f}" y="{y:.1f}" font-size="{CARD_DESC}" fill="{T["sub"]}">{esc(ln)}</text>')
            y += CARD_DLH
        return o

    def _svg_node(self, n):
        T, S = self.T, self.S
        o = []
        cx = n['_cx']
        if n['_icon']['status'] == 'none':
            x0, y0, x1, y1 = n['_box']
            o.append(f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{x1 - x0:.1f}" height="{y1 - y0:.1f}" rx="10" fill="{T["card_fill"]}" '
                     f'stroke="{T["accent"] if n.get("emphasis") else T["card_stroke"]}" stroke-width="{1.6 if n.get("emphasis") else 1.1}"/>')
            y = y0 + 10 + 12
            for ln in n['_lines']:
                o.append(f'<text x="{cx:.1f}" y="{y:.1f}" font-size="{LABEL_SIZE}" font-weight="600" fill="{T["text"]}" text-anchor="middle">{esc(ln)}</text>')
                y += LABEL_LH
            for ln in n['_sub']:
                o.append(f'<text x="{cx:.1f}" y="{y - 1:.1f}" font-size="{SUB_SIZE}" fill="{T["sub"]}" text-anchor="middle">{esc(ln)}</text>')
                y += SUB_LH
            return o
        ix0, iy0, ix1, iy1 = n['_ibox']
        tile = 10 if (T['tile'] or n.get('emphasis')) else 0
        if n.get('emphasis'):
            c0, c1, c2, c3 = n['_card']
            o.append(f'<rect x="{c0:.1f}" y="{c1:.1f}" width="{c2 - c0:.1f}" height="{c3 - c1:.1f}" '
                     f'rx="12" fill="{T["card_fill"]}" stroke="{T["accent"]}" stroke-width="1.6"/>')
        if T['tile']:
            o.append(f'<rect x="{ix0 - tile:.1f}" y="{iy0 - tile:.1f}" width="{S + 2 * tile:.1f}" height="{S + 2 * tile:.1f}" rx="12" fill="{T["tile"]}"/>')
        ic = n['_icon']
        uri = icon_data_uri(ic['path'], stroke_color=T['generic'] if ic.get('mono') == 'stroke' else None)
        pad = S * 0.08 if ic.get('mono') == 'stroke' else 0
        o.append(f'<image x="{ix0 + pad:.1f}" y="{iy0 + pad:.1f}" width="{S - 2 * pad:.1f}" height="{S - 2 * pad:.1f}" href="{uri}" '
                 f'xlink:href="{uri}" preserveAspectRatio="xMidYMid meet"/>')
        if ic.get('badge_path'):
            r = S * 0.22
            bx, by = ix1 - r * 0.35, iy1 - r * 0.35
            buri = icon_data_uri(ic['badge_path'])
            o.append(f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="{r:.1f}" fill="#FFFFFF" stroke="#CBD5E1" stroke-width="1"/>')
            o.append(f'<image x="{bx - r * 0.65:.1f}" y="{by - r * 0.65:.1f}" width="{r * 1.3:.1f}" height="{r * 1.3:.1f}" href="{buri}" '
                     f'xlink:href="{buri}" preserveAspectRatio="xMidYMid meet"/>')
        y = iy1 + tile + ICON_GAP + 12
        for ln in n['_lines']:
            o.append(f'<text x="{cx:.1f}" y="{y:.1f}" font-size="{LABEL_SIZE}" font-weight="600" fill="{T["text"]}" text-anchor="middle">{esc(ln)}</text>')
            y += LABEL_LH
        for ln in n['_sub']:
            o.append(f'<text x="{cx:.1f}" y="{y - 1:.1f}" font-size="{SUB_SIZE}" fill="{T["sub"]}" text-anchor="middle">{esc(ln)}</text>')
            y += SUB_LH
        return o

    # ---------- draw.io ----------
    def drawio(self):
        """Editable draw.io file at diagram scale 1: same positions as the SVG, every element a separate cell."""
        T = self.T
        top = (self.title_block[-1][3] + 30) if self.title_block else self.m
        ox, oy = self.m, top
        X = lambda x: round(x + ox, 1)
        Y = lambda y: round(y + oy, 1)
        page_w = max(self.W, self.W0 + 2 * self.m)
        mxfile = ET.Element('mxfile', host='arch-diagram', type='device')
        dg = ET.SubElement(mxfile, 'diagram', id='arch', name=str(self.spec.get('title', 'Architecture'))[:60])
        model = ET.SubElement(dg, 'mxGraphModel', dx='1200', dy='800', grid='0', gridSize='10', guides='1', tooltips='1',
                              connect='1', arrows='1', fold='1', page='0', pageScale='1', background=T['bg'], math='0', shadow='0')
        root = ET.SubElement(model, 'root')
        ET.SubElement(root, 'mxCell', id='0')
        ET.SubElement(root, 'mxCell', id='1', parent='0')
        ids = {}
        F = 'fontFamily=Inter;html=1;'

        def cell(cid, value, style, x, y, w, h):
            c = ET.SubElement(root, 'mxCell', id=cid, value=value, style=style, parent='1', vertex='1')
            ET.SubElement(c, 'mxGeometry', x=str(round(x, 1)), y=str(round(y, 1)), width=str(round(w, 1)), height=str(round(h, 1)), **{'as': 'geometry'})
            return c

        def img(cid, path, x, y, w, h, stroke=None, extra=''):
            uri = icon_data_uri(path, stroke_color=stroke, for_drawio=True)
            return cell(cid, '', f'shape=image;{F}imageAspect=1;aspect=fixed;{extra}image={uri};', x, y, w, h)

        for kind, txt, size, y in self.title_block:
            cell(f't_{kind}', esc(txt), f'text;{F}align=left;verticalAlign=bottom;fontSize={size};'
                 f'fontColor={T["text"] if kind == "title" else T["sub"]};{"fontStyle=1;" if kind == "title" else ""}',
                 self.m, y - size - 4, max(600, text_w(txt, size, 'semibold') + 40), size + 8)
        if self.byline:
            cell('t_byline', esc(self.byline), f'text;{F}align=right;verticalAlign=bottom;fontSize=14;fontColor={T["sub"]};',
                 page_w - self.m - 500, self.byline_y - 18, 500, 22)
        for g in sorted(self.groups.values(), key=self._depth):
            x0, y0, x1, y1 = g['_box']
            if x1 <= x0:
                continue
            fill, stroke, dash, hcol = self.gstyle(g)
            has_icon = g['_icon']['status'] != 'none'
            st = (f'rounded=1;absoluteArcSize=1;arcSize=24;{F}whiteSpace=wrap;verticalAlign=top;align=left;'
                  f'spacingLeft={36 if has_icon else 12};spacingTop=4;fontStyle=1;fontSize={HEADER_SIZE};fontColor={hcol};'
                  f'fillColor={fill};strokeColor={stroke};strokeWidth=1.4;' + ('dashed=1;dashPattern=6 4;' if dash else '') + 'container=0;')
            gid = 'g_' + g['id']
            ids[g['id']] = gid
            cell(gid, esc(self.header_text(g)), st, X(x0), Y(y0), x1 - x0, y1 - y0)
            if has_icon:
                img(gid + '_icon', g['_icon']['path'], X(x0 + 12), Y(y0 + 7), 18, 18,
                    stroke=hcol if g['_icon'].get('mono') == 'stroke' else None)
        for n in self.nodes.values():
            nid = 'n_' + n['id']
            ids[n['id']] = nid
            ic = n['_icon']
            if n['style'] == 'card':
                x0, y0, x1, y1 = n['_box']
                has_icon = ic['status'] != 'none'
                lab = '<br>'.join(f'<b>{esc(l)}</b>' for l in n['_title'])
                if n['_desc']:
                    lab += '<br><font style="font-size:13px" color="' + T['sub'] + '">' + esc(' '.join(n['_desc'])) + '</font>'
                cell(nid, lab, f'rounded=1;absoluteArcSize=1;arcSize=20;whiteSpace=wrap;{F}align=left;verticalAlign=middle;'
                     f'spacingLeft={CARD_PAD + (CARD_TILE + 12 if has_icon else 0)};spacingRight={CARD_PAD};fontSize={CARD_TITLE};'
                     f'fillColor={T["card_fill"]};strokeColor={T["accent"] if n.get("emphasis") else T["card_stroke"]};fontColor={T["text"]};',
                     X(x0), Y(y0), x1 - x0, y1 - y0)
                if has_icon:
                    fill, stroke, rc = self._card_tile(n)
                    iy = (y0 + y1) / 2 - CARD_TILE / 2
                    cell(nid + '_tile', '', f'rounded=1;absoluteArcSize=1;arcSize=18;{F}fillColor={fill};strokeColor={stroke};',
                         X(x0 + CARD_PAD), Y(iy), CARD_TILE, CARD_TILE)
                    mono = ic.get('mono') == 'stroke'
                    inset = 9 if mono else 8
                    img(nid + '_icon', ic['path'], X(x0 + CARD_PAD + inset), Y(iy + inset), CARD_TILE - 2 * inset, CARD_TILE - 2 * inset,
                        stroke=(rc or T['generic']) if mono else None)
                    if ic.get('badge_path'):
                        img(nid + '_badge', ic['badge_path'], X(x0 + CARD_PAD + CARD_TILE - 9), Y(iy + CARD_TILE - 9), 14, 14,
                            extra='imageBackground=#FFFFFF;imageBorder=#CBD5E1;')
            elif ic['status'] == 'none':
                x0, y0, x1, y1 = n['_box']
                lab = '<br>'.join(f'<b>{esc(l)}</b>' for l in n['_lines'])
                if n['_sub']:
                    lab += '<br>' + '<br>'.join(f'<font style="font-size:{SUB_SIZE}px" color="{T["sub"]}">{esc(l)}</font>' for l in n['_sub'])
                cell(nid, lab, f'rounded=1;absoluteArcSize=1;arcSize=20;whiteSpace=wrap;{F}fontSize={LABEL_SIZE};'
                     f'fillColor={T["card_fill"]};strokeColor={T["accent"] if n.get("emphasis") else T["card_stroke"]};fontColor={T["text"]};',
                     X(x0), Y(y0), x1 - x0, y1 - y0)
            else:
                lab = '<br>'.join(f'<b>{esc(l)}</b>' for l in n['_lines'])
                if n['_sub']:
                    lab += '<br>' + '<br>'.join(f'<font style="font-size:{SUB_SIZE}px" color="{T["sub"]}">{esc(l)}</font>' for l in n['_sub'])
                ix0, iy0, ix1, iy1 = n['_ibox']
                tile = 10 if (T['tile'] or n.get('emphasis')) else 0
                extra = f'imageBackground={T["tile"]};' if T['tile'] else ''
                if n.get('emphasis'):
                    extra = f'imageBackground={T["tile"] or T["card_fill"]};imageBorder={T["accent"]};'
                uri = icon_data_uri(ic['path'], stroke_color=T['generic'] if ic.get('mono') == 'stroke' else None, for_drawio=True)
                cell(nid, lab, f'shape=image;{F}verticalLabelPosition=bottom;verticalAlign=top;labelBackgroundColor=none;'
                     f'imageAspect=1;aspect=fixed;whiteSpace=nowrap;spacingTop={tile};fontSize={LABEL_SIZE};'
                     f'fontColor={T["text"]};{extra}image={uri};', X(ix0), Y(iy0), self.S, self.S)
                if ic.get('badge_path'):
                    r = self.S * 0.22
                    img(nid + '_badge', ic['badge_path'], X(ix1 - r * 1.1), Y(iy1 - r * 1.1), r * 1.5, r * 1.5,
                        extra='imageBackground=#FFFFFF;imageBorder=#CBD5E1;')
            if n.get('steps'):
                pw = self._node_pill_w(n)
                cell(nid + '_steps', esc(' · '.join(str(x) for x in n['steps'])),
                     f'rounded=1;arcSize=50;{F}fillColor={self.step_bg};strokeColor=none;fontColor={self.step_fg};fontSize=12;fontStyle=1;',
                     X(n['_box'][2] - 10 - pw), Y(n['_box'][1] - 11), pw, 22)
        for e in self.edges:
            if not e.get('_pts'):
                continue
            c = self.color(e.get('color'))
            val = esc(e.get('label', ''))
            style = ('edgeStyle=orthogonalEdgeStyle;rounded=1;' if self.edge_mode == 'ortho' or e.get('_custom') else 'curved=1;') + \
                    f'{F}endArrow=block;endFill=1;endSize=6;strokeColor={c};strokeWidth=1.6;fontSize=11;' \
                    f'fontColor={T["sub"]};labelBackgroundColor={T["pill_bg"]};'
            if e.get('style') == 'dashed':
                style += 'dashed=1;dashPattern=7 5;'
            elif e.get('style') == 'dotted':
                style += 'dashed=1;dashPattern=2 4;'
            if e.get('_start_arrow'):
                style += 'startArrow=block;startFill=1;startSize=6;'
            p0, p1 = e['_pts'][0], e['_pts'][-1]
            ce = ET.SubElement(root, 'mxCell', id=f'e_{e["i"]}', value=val, style=style, parent='1', edge='1',
                               source=ids[e['from']], target=ids[e['to']])
            geo = ET.SubElement(ce, 'mxGeometry', relative='1', **{'as': 'geometry'})
            inner = e['_pts'][1:-1]
            if inner and (self.edge_mode == 'ortho' or e.get('_custom')):
                arr = ET.SubElement(geo, 'Array', **{'as': 'points'})
                for p in inner:
                    ET.SubElement(arr, 'mxPoint', x=str(X(p[0])), y=str(Y(p[1])))
            ET.SubElement(geo, 'mxPoint', x=str(X(p0[0])), y=str(Y(p0[1])), **{'as': 'sourcePoint'})
            ET.SubElement(geo, 'mxPoint', x=str(X(p1[0])), y=str(Y(p1[1])), **{'as': 'targetPoint'})
            if e.get('step') and e.get('_label_box'):
                b = e['_label_box']
                cell(f'e_{e["i"]}_step', esc(e['step']), f'ellipse;{F}fillColor={self.step_bg};strokeColor=none;fontColor={self.step_fg};'
                     'fontSize=11;fontStyle=1;', X(b[0] + 1), Y((b[1] + b[3]) / 2 - 9), 18, 18)
        # steps, roles, legend lines and footer below the diagram
        ly = Y(self.H0) + 36
        if self.steps_title:
            cell('steps_title', esc(self.steps_title.upper()), f'text;{F}align=left;fontSize=13;fontStyle=1;fontColor={T["sub"]};',
                 self.m, ly, 600, 22)
            ly += 34
        col_h = 0
        for ci, col in enumerate(self.legend_items):
            y = ly
            for st in col:
                x = self.m + ci * (self.legend_colw + 40)
                cell(f'step_{st["n"]}_n', esc(st['n']), f'ellipse;{F}fillColor={self.step_bg};strokeColor=none;fontColor={self.step_fg};'
                     'fontSize=12;fontStyle=1;', x, y, 22, 22)
                parts = []
                if st.get('title'):
                    parts.append(f'<b>{esc(st["title"])}</b> ')
                parts.append(f'<font color="{T["sub"] if st.get("title") else T["text"]}">{esc(st.get("text", ""))}</font>')
                risk = (self.roles.get('risk') or {}).get('color', '#C5221F')
                if st.get('stops'):
                    parts.append(f'<br><b><font color="{risk}">Stops: {esc(st["stops"])}</font></b>')
                if st.get('note'):
                    parts.append(f'<br><b>{esc(st["note"])}</b>')
                h = len(st['_lines']) * STEP_LH + 4
                cell(f'step_{st["n"]}', ''.join(parts), f'text;{F}align=left;verticalAlign=top;whiteSpace=wrap;fontSize=14;'
                     f'fontColor={T["text"]};spacingTop=0;', x + 30, y - 2, self.legend_colw - 34, h)
                y += len(st['_lines']) * STEP_LH + 14
            col_h = max(col_h, y - ly)
        ly += col_h + 16
        if self.roles_y is not None:
            x = self.m
            for rid, r in self.roles.items():
                lab = r.get('label', rid)
                cell(f'role_{rid}_sw', '', f'rounded=1;arcSize=20;{F}fillColor={r.get("color", "#64748B")};strokeColor=none;', x, ly + 3, 15, 15)
                cell(f'role_{rid}', esc(lab), f'text;{F}align=left;fontSize=14;fontColor={T["text"]};', x + 22, ly, text_w(lab, 14.5) + 20, 22)
                x += 23 + text_w(lab, 14.5) + 48
            ly += 34
        if self.footer:
            cell('footer', esc(self.footer), f'text;{F}align=left;fontSize=12;fontColor={T["sub"]};', self.m, ly, 800, 20)
        ET.indent(mxfile)
        return ET.tostring(mxfile, encoding='unicode')

    # ---------- run ----------
    def run(self):
        self.load()
        self.measure()
        if self.layout_mode == 'grid':
            self.grid_layout()
        else:
            self.layout()
        self.build_edges()
        self.place_labels()
        self.compose()
        outdir = Path(self.args.out_dir).expanduser()
        outdir.mkdir(parents=True, exist_ok=True)
        base = self.args.name or Path(self.args.spec).stem
        if self.theme_name != 'light' and not self.args.name:
            base += f'_{self.theme_name}'
        fmts = [f.strip() for f in self.args.formats.split(',')]
        written = []
        svg = self.svg()
        svg_path = outdir / f'{base}.svg'
        svg_path.write_text(svg, encoding='utf-8')
        if 'svg' in fmts:
            written.append(str(svg_path))
        if 'png' in fmts:
            png = outdir / f'{base}.png'
            z = float(self.args.png_scale)
            r = subprocess.run(['rsvg-convert', '-w', str(int(self.W * z)), '-h', str(int(self.H * z)), '-o', str(png), str(svg_path)],
                               capture_output=True, text=True)
            if r.returncode != 0:
                self.warnings.append('png export failed: ' + r.stderr.strip())
            else:
                written.append(str(png))
        if 'svg' not in fmts:
            svg_path.unlink()
        if 'drawio' in fmts:
            p = outdir / f'{base}.drawio'
            p.write_text(self.drawio(), encoding='utf-8')
            written.append(str(p))
        if self.args.debug:
            (outdir / f'{base}.dot').write_text(getattr(self, 'dot_src', ''))
        report = {'outputs': written, 'canvas': [round(self.W), round(self.H)], 'scale': round(self.s, 3),
                  'effective_label_px': round(self.smallest_px, 1), 'missing_icons': self.missing,
                  'unknown_icon_keys': self.unknown, 'warnings': self.warnings}
        (outdir / f'{base}.report.json').write_text(json.dumps(report, indent=1))
        print(json.dumps(report, indent=1))
        return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('spec')
    ap.add_argument('--out-dir', default='.')
    ap.add_argument('--name')
    ap.add_argument('--formats', default='svg,png,drawio')
    ap.add_argument('--preset')
    ap.add_argument('--theme')
    ap.add_argument('--png-scale', default='2')
    ap.add_argument('--icons-local', help='extra local icon folder (default ./arch-icons-local or $ARCH_ICONS_LOCAL)')
    ap.add_argument('--debug', action='store_true')
    args = ap.parse_args()
    if not shutil.which('dot'):
        sys.exit('graphviz (dot) not found: install graphviz')
    if not shutil.which('rsvg-convert') and 'png' in args.formats:
        sys.exit('rsvg-convert not found: install librsvg2-bin, or pass --formats svg,drawio')
    spec = yaml.safe_load(open(args.spec))
    Renderer(spec, args, Path(args.spec).resolve().parent).run()


if __name__ == '__main__':
    main()
