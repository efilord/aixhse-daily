"""Theme resolution: light/dark mode that alternates per content group + a colour palette chosen from the content.

  resolve(draft, key) -> {"mode", "palette", "bg", "fg", "muted", "body", "panel", "grid", "line", "accent", "accent2"}

Mode: draft["theme"] ("dark"|"light") wins; otherwise the opposite of the last published package of the same group
(news cards / reels / quiz) in content/history.jsonl. Palette: draft["palette"] (a key of config/themes.json
"palettes"), else the news category's palette, else the group default.
"""
import json, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def cfg():
    with open(os.path.join(ROOT, 'config', 'themes.json'), encoding='utf-8') as f:
        return json.load(f)


def rgb(h):
    h = h.lstrip('#'); return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def group(t):
    return t if t in ('reel', 'quiz') else 'news'


def pick_mode(dr, key):
    if dr.get('theme') in ('dark', 'light'):
        return dr['theme']
    hist = os.path.join(ROOT, 'content', 'history.jsonl')
    rows = []
    if os.path.exists(hist):
        for l in open(hist, encoding='utf-8'):
            if l.strip():
                r = json.loads(l)
                if r.get('key') != key and group(r.get('type')) == group(dr.get('type')):
                    rows.append(r)
    for r in reversed(rows):
        m = (r.get('theme') or {}).get('mode') if isinstance(r.get('theme'), dict) else r.get('theme')
        if m in ('dark', 'light'):
            return 'light' if m == 'dark' else 'dark'
    return 'light' if rows else 'dark'           # everything before themes existed was dark


def resolve(dr, key):
    c = cfg(); g = group(dr.get('type'))
    name = dr.get('palette') or c['category_palette'].get(dr.get('category', ''), '') or c['default_palette'][g]
    if name not in c['palettes']:
        raise ValueError(f'unknown palette {name!r}; use one of: ' + ', '.join(c['palettes']))
    mode = pick_mode(dr, key); m = c['modes'][mode]; p = c['palettes'][name]
    t = {k: tuple(v) for k, v in m.items()}
    t.update(mode=mode, palette=name, accent=rgb(p['accent']), accent2=rgb(p['accent2']))
    return t


def _lum(c):
    def ch(v):
        v /= 255; return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(x) for x in c[:3]); return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    la, lb = _lum(a), _lum(b); return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def readable(c, bg, need=3.2):
    """Darken (on light bg) or lighten (on dark bg) a colour until it reads as text on bg."""
    c = tuple(c[:3]); target = (0, 0, 0) if _lum(bg) > 0.4 else (255, 255, 255)
    for i in range(21):
        if contrast(c, bg) >= need:
            return c
        c = tuple(int(x + (t - x) * 0.08) for x, t in zip(c, target))
    return c


def on(c):
    """Text colour to put on a solid fill of colour c."""
    return (20, 20, 20) if _lum(c) > 0.45 else (255, 255, 255)
