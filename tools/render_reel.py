#!/usr/bin/env python3
"""HSE reel renderer: spec.json -> 1080x1920 MP4 + cover.png + QA frames. Needs Pillow (with raqm for Persian) and ffmpeg.

aiXhse-daily fork of the hse-reel-maker renderer. Changes: branded footer pill (bot handle + site) on every
scene, a `brand` end scene (CTA to the Bale bot and the site), standard codes keep Latin digits, repo fonts."""
import argparse, glob, json, math, os, re, shutil, struct, subprocess, sys, wave
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import fa as _fa, FONT_DIR as _REPO_FONTS
from theme import readable as _readable, on as _on
from PIL import Image, ImageDraw, ImageFont, features

W, H = 1080, 1920
SAFE = dict(x0=90, x1=950, y0=300, y1=1460)          # keep clear of Instagram UI (top bar, caption, right buttons)
COLORS = {'warning': (246, 192, 0), 'prohibition': (200, 16, 46), 'mandatory': (0, 94, 184), 'safe': (0, 140, 70)}
BG, FG, MUTED, DARK = (14, 17, 22), (245, 245, 240), (165, 174, 186), (20, 20, 20)
WHITE = (255, 255, 255)
BODY, PANEL, GRID, LINE = (222, 227, 234), (24, 29, 37), (20, 24, 31), (52, 60, 72)
ACCENT, ACCENT2, MODE = COLORS['warning'], COLORS['mandatory'], 'dark'


def set_theme(t):
    """Apply a theme from tools/theme.py resolve(): light/dark mode + content palette (accent colours)."""
    global BG, FG, MUTED, BODY, PANEL, GRID, LINE, ACCENT, ACCENT2, MODE
    if not t:
        return
    BG, FG, MUTED, BODY, PANEL, GRID, LINE = (tuple(t[k]) for k in ('bg', 'fg', 'muted', 'body', 'panel', 'grid', 'line'))
    ACCENT, ACCENT2, MODE = tuple(t['accent']), tuple(t['accent2']), t['mode']


def ink(c):
    """Colour c adjusted so it reads as text on the current background."""
    return _readable(c, BG)
FA_DIGITS = str.maketrans('0123456789', '۰۱۲۳۴۵۶۷۸۹')
LABELS = {'fa': dict(do='درست', dont='نادرست', source='منبع'), 'en': dict(do='DO', dont="DON'T", source='Source')}


def find_font(bold, font_dir):
    names = ['Vazirmatn-ExtraBold.ttf', 'Vazirmatn-Bold.ttf'] if bold else ['Vazirmatn-Medium.ttf', 'Vazirmatn-Regular.ttf']
    for d in [font_dir, _REPO_FONTS, os.path.dirname(os.path.abspath(__file__)), os.path.expanduser('~/.fonts'), '/usr/share/fonts']:
        for n in names:
            hits = glob.glob(os.path.join(d or '.', '**', n), recursive=True) if d else []
            if hits:
                return hits[0]
    fb = glob.glob('/usr/share/fonts/**/DejaVuSans-Bold.ttf' if bold else '/usr/share/fonts/**/DejaVuSans.ttf', recursive=True)
    if fb:
        print('WARNING: Vazirmatn not found, falling back to DejaVu Sans (Persian will look plain).', file=sys.stderr)
        return fb[0]
    sys.exit('No usable font found. Pass --font-dir with Vazirmatn TTFs.')


class Typo:
    def __init__(self, rtl, font_dir):
        self.kw = dict(direction='rtl', language='fa') if rtl else {}
        if rtl and not features.check('raqm'):
            sys.exit('Pillow lacks raqm (libraqm): Persian letters would render disconnected. Install libraqm or use another machine.')
        self.paths = {True: find_font(True, font_dir), False: find_font(False, font_dir)}
        self.cache = {}

    def font(self, size, bold):
        k = (size, bold)
        if k not in self.cache:
            self.cache[k] = ImageFont.truetype(self.paths[bold], size, layout_engine=ImageFont.Layout.RAQM if features.check('raqm') else ImageFont.Layout.BASIC)
        return self.cache[k]

    def _wrap(self, text, f, maxw):
        lines, cur = [], ''
        for para in str(text).split('\n'):
            for w in para.split():
                t = (cur + ' ' + w).strip()
                if f.getlength(t, **self.kw) <= maxw or not cur:
                    cur = t
                else:
                    lines.append(cur); cur = w
            lines.append(cur); cur = ''
        return lines

    def block(self, text, size, bold, color, maxw=SAFE['x1'] - SAFE['x0'], spacing=1.3, align='center'):
        """Wrap text to maxw with balanced line lengths (no orphan words) and return an RGBA image."""
        f = self.font(size, bold)
        lines = self._wrap(text, f, maxw)
        if len(lines) > 1 and '\n' not in str(text):
            lo, hi = maxw // 3, maxw
            while hi - lo > 8:
                mid = (lo + hi) // 2
                if len(self._wrap(text, f, mid)) <= len(lines): hi = mid
                else: lo = mid
            lines = self._wrap(text, f, hi)
        lh = int(size * spacing)
        img = Image.new('RGBA', (maxw, lh * len(lines) + int(size * 0.35)), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        for i, ln in enumerate(lines):
            lw = f.getlength(ln, **self.kw)
            x = (maxw - lw) / 2 if align == 'center' else (maxw - lw if self.kw else 0)
            d.text((x, i * lh), ln, font=f, fill=color, **self.kw)
        return img


def icon(kind, size, color=None):
    s, im = size, Image.new('RGBA', (size, size), (0, 0, 0, 0))
    d, c, lw = ImageDraw.Draw(im), color, max(6, size // 12)
    if kind == 'warning':
        p = [(s / 2, s * .06), (s * .96, s * .9), (s * .04, s * .9)]
        d.polygon(p, fill=COLORS['warning']); d.line(p + [p[0]], fill=DARK, width=lw, joint='curve')
        d.rounded_rectangle([s * .46, s * .32, s * .54, s * .64], radius=lw // 2, fill=DARK); d.ellipse([s * .45, s * .7, s * .55, s * .8], fill=DARK)
    elif kind == 'prohibition':
        d.ellipse([lw, lw, s - lw, s - lw], outline=COLORS['prohibition'], width=lw * 2)
        a = s * .5 - lw * 2.2; d.line([(s / 2 - a * .7, s / 2 - a * .7), (s / 2 + a * .7, s / 2 + a * .7)], fill=COLORS['prohibition'], width=lw * 2)
    elif kind in ('mandatory', 'info'):
        d.ellipse([0, 0, s - 1, s - 1], fill=COLORS['mandatory'])
        d.ellipse([s * .45, s * .2, s * .55, s * .3], fill=WHITE); d.rounded_rectangle([s * .45, s * .38, s * .55, s * .8], radius=lw // 2, fill=WHITE)
    elif kind in ('check', 'safe'):
        d.rounded_rectangle([0, 0, s - 1, s - 1], radius=s // 5, fill=color or COLORS['safe'])
        d.line([(s * .24, s * .52), (s * .43, s * .7), (s * .78, s * .3)], fill=WHITE, width=lw * 2 // 1 if s < 150 else lw + 4, joint='curve')
    elif kind == 'cross':
        d.ellipse([0, 0, s - 1, s - 1], fill=COLORS['prohibition'])
        d.line([(s * .3, s * .3), (s * .7, s * .7)], fill=WHITE, width=lw + 4); d.line([(s * .7, s * .3), (s * .3, s * .7)], fill=WHITE, width=lw + 4)
    elif kind == 'badge':
        d.ellipse([0, 0, s - 1, s - 1], fill=color)
    return im


def stripes(w, h, color):
    im = Image.new('RGB', (w, h), DARK); d = ImageDraw.Draw(im)
    for x in range(-h, w + h, 56):
        d.polygon([(x, h), (x + 28, h), (x + 28 + h, 0), (x + h, 0)], fill=color)
    return im


def scene_layout(sc, ty, lang, digits):
    """Return (accent, layers). Each layer: [image, x, y, appear_time]."""
    fx = _fa if digits else str
    kind = sc.get('color', {'hook': 'warning', 'stat': 'prohibition', 'cta': 'safe', 'checklist': 'mandatory'}.get(sc['type'], 'mandatory'))
    acc, L, cx = COLORS.get(kind, COLORS['warning']), [], lambda im: (W - im.width) // 2
    if 'color' not in sc and sc['type'] in ('hook', 'point', 'stat'):
        acc = ACCENT                             # no ISO meaning requested: use the content palette
    stack = []                                   # (image, appear) laid out top-down, then vertically centred
    t = sc['type']
    if t == 'hook':
        stack += [(icon(sc.get('icon', kind), 240), 0.0)]
        if sc.get('kicker'): stack += [(ty.block(fx(sc['kicker']), 48, True, ink(acc)), 0.15)]
        stack += [(ty.block(fx(sc['title']), 104, True, FG), 0.25)]
        if sc.get('subtitle'): stack += [(ty.block(fx(sc['subtitle']), 58, False, MUTED), 0.7)]
    elif t == 'point':
        b = icon('badge', 150, acc); f = ty.font(84, True); dd = ImageDraw.Draw(b)
        n = fx(sc.get('index', '')); dd.text((75, 78), n, font=f, fill=_on(acc), anchor='mm', **ty.kw)
        stack += [(b if sc.get('index') else icon(sc.get('icon', kind), 150), 0.0), (ty.block(fx(sc['title']), 90, True, FG), 0.2)]
        if sc.get('body'): stack += [(ty.block(fx(sc['body']), 60, False, BODY), 0.55)]
    elif t == 'dodont':
        lab = LABELS.get(lang, LABELS['en'])
        for i, (k, ic, col) in enumerate([('dont', 'cross', COLORS['prohibition']), ('do', 'check', COLORS['safe'])]):
            pw = SAFE['x1'] - SAFE['x0']
            hd = ty.block(sc.get(k + '_label', lab[k]), 54, True, ink(col), maxw=pw - 60)
            bd = ty.block(fx(sc[k]), 58, False, FG, maxw=pw - 60)
            panel = Image.new('RGBA', (pw, 40 + 110 + 14 + hd.height + bd.height + 30), (0, 0, 0, 0)); pd = ImageDraw.Draw(panel)
            pd.rounded_rectangle([0, 0, panel.width - 1, panel.height - 1], radius=36, fill=PANEL, outline=col, width=6)
            panel.alpha_composite(icon(ic, 110), ((panel.width - 110) // 2, 36))
            panel.alpha_composite(hd, (30, 160)); panel.alpha_composite(bd, (30, 160 + hd.height))
            stack += [(panel, 0.1 + i * 0.9)]
    elif t == 'stat':
        stack += [(ty.block(fx(sc['value']), 190, True, ink(acc)), 0.0), (ty.block(fx(sc['label']), 70, True, FG), 0.35)]
        if sc.get('source'): stack += [(ty.block(f"{LABELS.get(lang, LABELS['en'])['source']}: {sc['source']}", 36, False, MUTED), 0.8)]
    elif t == 'checklist':
        stack += [(ty.block(fx(sc['title']), 84, True, FG), 0.0)]
        for i, it in enumerate(sc['items']):
            row = Image.new('RGBA', (SAFE['x1'] - SAFE['x0'], 120), (0, 0, 0, 0)); tb = ty.block(fx(it), 58, False, FG, maxw=row.width - 120, align='side')
            row = Image.new('RGBA', (row.width, max(110, tb.height)), (0, 0, 0, 0)); ck = icon('check', 84, COLORS['safe'])
            if ty.kw: row.alpha_composite(ck, (row.width - 84, 8)); row.alpha_composite(tb, (0, 10))
            else: row.alpha_composite(ck, (0, 8)); row.alpha_composite(tb, (110, 10))
            stack += [(row, 0.45 + i * 0.55)]
    elif t == 'brand':
        q = icon('badge', 190, COLORS['mandatory']); qd = ImageDraw.Draw(q)
        qd.text((95, 92), '؟' if ty.kw else '?', font=ty.font(130, True), fill=WHITE, anchor='mm', **ty.kw)
        stack += [(q, 0.0), (ty.block(fx(sc.get('title', 'سؤال ایمنی داری؟')), 96, True, FG), 0.15)]
        hp = pill(ty, sc.get('handle', '@aiXhsebot'), 76, WHITE, COLORS['mandatory'], COLORS['warning'])
        stack += [(flank(hp, sc.get('handle_emoji', ''), 96), 0.45)]
        if sc.get('subtitle'):
            sub = ty.block(fx(sc['subtitle']), 54, True, ink(COLORS['warning']), maxw=SAFE['x1'] - SAFE['x0'] - 120)
            stack += [(lead(sub, sc.get('subtitle_emoji', ''), 64, rtl=bool(ty.kw)), 0.75)]
        if sc.get('site_intro'):
            if has_symbols(sc['site_intro']):
                stack += [(symline(ty, sc['site_intro'], 56, FG, ink(COLORS['warning'])), 0.95)]
            else:
                si = ty.block(fx(sc['site_intro']), 50, True, FG, maxw=SAFE['x1'] - SAFE['x0'] - 160)
                se = sc.get('site_intro_emoji') or ['', '']
                stack += [(ends(si, se[0], se[1], 60, rtl=bool(ty.kw)), 0.95)]
        stack += [(pill(ty, sc.get('site', 'https://aiXhse.ir'), 62, WHITE, COLORS['safe'], None), 1.1)]
        sg = slogan(sc.get('slogan', ''), 42, ink(COLORS['warning']))
        if sg is not None:
            if sg.width > SAFE['x1'] - SAFE['x0']: sg = sg.resize((SAFE['x1'] - SAFE['x0'], int(sg.height * (SAFE['x1'] - SAFE['x0']) / sg.width)), Image.LANCZOS)
            stack += [(sg, 1.3)]
    elif t == 'cta':
        stack += [(icon(sc.get('icon', 'safe'), 170), 0.0), (ty.block(fx(sc['title']), 92, True, FG), 0.2)]
        if sc.get('subtitle'): stack += [(ty.block(fx(sc['subtitle']), 52, False, MUTED), 0.5)]
    else:
        sys.exit(f"Unknown scene type: {t}")
    gap = 34 if t == 'brand' else 46; total = sum(im.height for im, _ in stack) + gap * (len(stack) - 1)
    y = SAFE['y0'] + max(0, (SAFE['y1'] - SAFE['y0'] - total) // 2)
    if total > SAFE['y1'] - SAFE['y0']:
        print(f"WARNING: scene '{t}' text is too tall ({total}px > {SAFE['y1'] - SAFE['y0']}px); shorten it.", file=sys.stderr)
    for im, ap in stack:
        L.append([im, cx(im), y, ap]); y += im.height + gap
    return acc, kind, L


def slogan(text, size, color):
    """Brand slogan in Old Persian cuneiform (fonts/NotoSansOldPersian, OFL). None if the font is missing."""
    fp = os.path.join(_REPO_FONTS, 'NotoSansOldPersian-Regular.ttf')
    if not text or not os.path.exists(fp):
        return None
    f = ImageFont.truetype(fp, size)
    x0, y0, x1, y1 = f.getbbox(text)
    im = Image.new('RGBA', (x1 - x0 + 8, y1 - y0 + 8), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((4 - x0, 4 - y0), text, font=f, fill=color)
    return im


EMOJI_FONT = '/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf'


_SYM_FONTS = ('NotoSansSymbols2-Regular.ttf', 'NotoSansSymbols-Regular.ttf')
_SYM_STATIC = {'✰': 0, '⛑': 0, '✦': 0, '✧': 0, '★': 0, '◎': 0, '✓': 0, '⚕': 1, '⚘': 1}
_CMAPS = {}


def _sym_font(ch):
    """Path of the repo symbol font that has `ch` (monochrome brand symbols), else None."""
    for k, name in enumerate(_SYM_FONTS):
        p = os.path.join(_REPO_FONTS, name)
        if not os.path.exists(p):
            continue
        if p not in _CMAPS:
            try:
                from fontTools.ttLib import TTFont
                _CMAPS[p] = set(TTFont(p).getBestCmap())
            except Exception:
                _CMAPS[p] = {ord(c) for c, i in _SYM_STATIC.items() if i == k}
        if ord(ch) in _CMAPS[p]:
            return p
    return None


def symbol(ch, size, color=None):
    """A monochrome text symbol (✰ ⚕ ⛑ ⚘ …) as an RGBA image, drawn in the accent colour. None if no font has it."""
    ch = (ch or '').replace('\ufe0e', '').replace('\ufe0f', '')
    if len(ch) != 1 or ord(ch) < 0x2000:
        return None
    p = _sym_font(ch)
    if not p:
        return None
    f = ImageFont.truetype(p, int(size * 1.15))
    x0, y0, x1, y1 = f.getbbox(ch)
    im = Image.new('RGBA', (x1 - x0 + 6, y1 - y0 + 6), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((3 - x0, 3 - y0), ch, font=f, fill=color or ACCENT)
    r = size / max(im.size)
    return im.resize((max(1, int(im.width * r)), max(1, int(im.height * r))), Image.LANCZOS)


def symline(ty, text, size, color, sym_color=None, gap=None):
    """One left-to-right line that mixes Vazirmatn text and repo symbol-font glyphs (e.g. «aiXhse | ⚕︎ ⛑︎ ⚘»)."""
    text = text.replace('\ufe0e', '').replace('\ufe0f', '').replace('\u200f', '')
    f = ty.font(size, True); gap = gap if gap is not None else max(4, size // 6)
    parts, buf = [], ''
    def flush():
        nonlocal buf
        if buf.strip():
            x0, y0, x1, y1 = f.getbbox(buf.strip())
            im = Image.new('RGBA', (x1 - x0 + 6, int(size * 1.5)), (0, 0, 0, 0))
            ImageDraw.Draw(im).text((3 - x0, int(size * 0.2)), buf.strip(), font=f, fill=color)
            parts.append(im)
        buf = ''
    for ch in text:
        s = symbol(ch, int(size * 1.2), sym_color or color) if ord(ch) >= 0x2000 else None
        if s is not None:
            flush(); parts.append(s)
        elif ch == ' ':
            flush()
        else:
            buf += ch
    flush()
    if not parts:
        return Image.new('RGBA', (1, 1), (0, 0, 0, 0))
    h = max(p.height for p in parts)
    out = Image.new('RGBA', (sum(p.width for p in parts) + gap * (len(parts) - 1), h), (0, 0, 0, 0))
    x = 0
    for p in parts:
        out.alpha_composite(p, (x, (h - p.height) // 2)); x += p.width + gap
    return out


def has_symbols(text):
    return any(ord(c) >= 0x2000 and _sym_font(c) for c in (text or '').replace('\ufe0e', '').replace('\ufe0f', ''))

def emoji(ch, size):
    """Colour emoji as an RGBA image (Noto Color Emoji is a 109 px bitmap font, so draw then scale). None if unavailable."""
    sym = symbol(ch, size)
    if sym is not None:
        return sym
    if not ch or not os.path.exists(EMOJI_FONT):
        return None
    try:
        f = ImageFont.truetype(EMOJI_FONT, 109, layout_engine=ImageFont.Layout.RAQM if features.check('raqm') else ImageFont.Layout.BASIC)
        im = Image.new('RGBA', (220, 160), (0, 0, 0, 0))
        ImageDraw.Draw(im).text((110, 80), ch, font=f, embedded_color=True, anchor='mm')
        bb = im.getbbox()
        if not bb:
            return None
        im = im.crop(bb); r = size / max(im.size)
        return im.resize((max(1, int(im.width * r)), max(1, int(im.height * r))), Image.LANCZOS)
    except Exception:
        return None


def flank(im, ch, size, gap=18):
    """Put the same emoji on both sides of an image (e.g. 🎖️ pill 🎖️)."""
    e = emoji(ch, size)
    if e is None:
        return im
    out = Image.new('RGBA', (im.width + 2 * (e.width + gap), max(im.height, e.height)), (0, 0, 0, 0))
    out.alpha_composite(e, (0, (out.height - e.height) // 2))
    out.alpha_composite(im, (e.width + gap, (out.height - im.height) // 2))
    out.alpha_composite(e, (out.width - e.width, (out.height - e.height) // 2))
    return out


def ends(im, start, end, size, rtl=True, gap=14):
    """Emoji at the start and the end of a text image (start is on the right for RTL)."""
    a, z = emoji(start, size), emoji(end, size)
    parts = [x for x in ((z, im, a) if rtl else (a, im, z)) if x is not None]
    out = Image.new('RGBA', (sum(x.width for x in parts) + gap * (len(parts) - 1), max(x.height for x in parts)), (0, 0, 0, 0))
    x = 0
    for p in parts:
        out.alpha_composite(p, (x, (out.height - p.height) // 2)); x += p.width + gap
    return out


def lead(im, ch, size, rtl=True, gap=16):
    """Put an emoji before a text image (on the right for RTL)."""
    e = emoji(ch, size)
    if e is None:
        return im
    out = Image.new('RGBA', (im.width + e.width + gap, max(im.height, e.height)), (0, 0, 0, 0))
    ex, tx = (out.width - e.width, 0) if rtl else (0, e.width + gap)
    out.alpha_composite(e, (ex, (out.height - e.height) // 2))
    out.alpha_composite(im, (tx, (out.height - im.height) // 2))
    return out


def pill(ty, text, size, color, fill, border, padx=56, pady=24):
    f = ty.font(size, True); lw = int(f.getlength(text)); h = int(size * 1.25)
    im = Image.new('RGBA', (lw + 2 * padx, h + 2 * pady), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, im.width - 1, im.height - 1], radius=im.height // 2, fill=fill, outline=border, width=6 if border else 0)
    d.text((im.width / 2, im.height / 2 + size * 0.06), text, font=f, fill=color, anchor='mm')
    return im


def brand_footer(ty, handle, site):
    """Black pill with yellow border: '@handle  •  site'. Latin text, so it is drawn LTR."""
    f1, f2 = ty.font(46, True), ty.font(42, True)
    w1, w2, gap = int(f1.getlength(handle)), int(f2.getlength(site)), 70
    im = Image.new('RGBA', (w1 + w2 + gap + 120, 96), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, im.width - 1, im.height - 1], radius=48, fill=(10, 10, 10, 235), outline=COLORS['warning'], width=4)
    d.text((60, 48), handle, font=f1, fill=COLORS['warning'], anchor='lm')
    d.ellipse([60 + w1 + gap // 2 - 7, 41, 60 + w1 + gap // 2 + 7, 55], fill=COLORS['safe'])
    d.text((60 + w1 + gap, 48), site, font=f2, fill=WHITE, anchor='lm')
    return im


def background(acc, kind, handle, brand, ty, show_footer=True):
    bg = Image.new('RGB', (W, H), BG); glow = Image.new('RGBA', (W, H), (0, 0, 0, 0)); g = ImageDraw.Draw(glow)
    for r in range(620, 0, -40):
        g.ellipse([W - r, -r // 2, W + r, r * 1.5], fill=acc + (int((10 if MODE == 'dark' else 6) * (1 - r / 620) * 4),))
    bg.paste(glow, (0, 0), glow)
    band = stripes(W, 34, ACCENT); bg.paste(band, (0, 236))
    if show_footer and (handle or brand):
        fb = brand_footer(ty, handle or '', brand or ''); bg.paste(fb, ((W - fb.width) // 2, SAFE['y1'] + 34), fb)
    return bg


def ease(x):
    x = min(max(x, 0.0), 1.0); return 1 - (1 - x) ** 3


def faded(im, a, cache):
    q = round(a * 12) / 12
    if q >= 1: return im
    k = (id(im), q)
    if k not in cache:
        c = im.copy(); c.putalpha(im.getchannel('A').point(lambda v: int(v * q))); cache[k] = c
    return cache[k]


def blips(path, starts, total, sr=44100):
    n = int(total * sr); buf = [0.0] * n
    for s in starts:
        for i in range(int(0.09 * sr)):
            j = int(s * sr) + i
            if j < n:
                tt = i / sr; buf[j] += 0.22 * math.sin(2 * math.pi * (900 - 3500 * tt) * tt) * math.exp(-tt * 45)
    with wave.open(path, 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes(b''.join(struct.pack('<h', int(max(-1, min(1, v)) * 32767)) for v in buf))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('spec'); ap.add_argument('-o', '--out', default='reel.mp4'); ap.add_argument('--font-dir', default='')
    ap.add_argument('--qa-dir', default=''); ap.add_argument('--fps', type=int, default=30)
    a = ap.parse_args()
    spec = json.load(open(a.spec, encoding='utf-8'))
    set_theme(spec.get('theme'))
    lang = spec.get('lang', 'fa'); rtl = lang in ('fa', 'ar', 'ur'); digits = spec.get('persian_digits', lang == 'fa')
    ty = Typo(rtl, a.font_dir); fps = a.fps
    scenes, starts, t0 = [], [], 0.0
    for sc in spec['scenes']:
        dur = float(sc.get('dur', 4)); words = len(' '.join(str(sc.get(k, '')) for k in ('title', 'subtitle', 'body', 'label', 'do', 'dont', 'kicker')).split()) + sum(len(i.split()) for i in sc.get('items', []))
        if words / max(dur - 0.6, 0.5) > 3.2:
            print(f"WARNING: '{sc['type']}' has {words} words in {dur}s; viewers need ~{words / 3.2 + 0.6:.1f}s.", file=sys.stderr)
        acc, kind, layers = scene_layout(sc, ty, lang, digits)
        scenes.append((t0, dur, acc, background(acc, kind, spec.get('handle', ''), spec.get('brand', ''), ty, sc['type'] != 'brand'), layers)); starts.append(t0); t0 += dur
    total = t0; nfr = int(round(total * fps)); out = os.path.abspath(a.out); work = out + '.work'; os.makedirs(work, exist_ok=True)
    wav = os.path.join(work, 'sfx.wav'); blips(wav, starts if spec.get('sfx', True) else [], total)
    music = spec.get('music')
    cmd = ['ffmpeg', '-loglevel', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(fps), '-i', '-', '-i', wav]
    if music and os.path.exists(music):
        cmd += ['-i', music, '-filter_complex', f'[2:a]volume={spec.get("music_volume", 0.25)},afade=t=out:st={max(0, total - 1.2)}:d=1.2[m];[1:a][m]amix=inputs=2:duration=first:normalize=0[a]', '-map', '0:v', '-map', '[a]']
    else:
        cmd += ['-map', '0:v', '-map', '1:a']
    cmd += ['-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '160k', '-t', f'{total:.3f}', '-movflags', '+faststart', out]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE); cache = {}
    qa = {int((s + d - 0.35) * fps): i for i, (s, d, *_ ) in enumerate(scenes)}
    if a.qa_dir: os.makedirs(a.qa_dir, exist_ok=True)
    si = 0
    for f in range(nfr):
        t = f / fps
        while si + 1 < len(scenes) and t >= scenes[si + 1][0]: si += 1
        s0, dur, acc, bg, layers = scenes[si]; lt = t - s0; frame = bg.copy()
        out_a = ease((dur - lt) / 0.22) if si + 1 < len(scenes) else 1.0
        for im, x, y, apt in layers:
            p = ease((lt - apt) / 0.45); al = min(p, out_a)
            if al <= 0.01: continue
            frame.paste(faded(im, al, cache), (x, int(y + (1 - p) * 70)), faded(im, al, cache))
        d = ImageDraw.Draw(frame); d.rectangle([0, 270, int(W * (t / total)), 278], fill=acc)
        proc.stdin.write(frame.tobytes())
        if a.qa_dir and f in qa: frame.save(os.path.join(a.qa_dir, f'scene{qa[f] + 1:02d}.jpg'), quality=80)
        if si == 0 and f == int(min(scenes[0][1] - 0.4, 2.0) * fps): frame.save(os.path.splitext(out)[0] + '_cover.png')
    proc.stdin.close(); rc = proc.wait(); shutil.rmtree(work, ignore_errors=True)
    if rc: sys.exit(f'ffmpeg failed ({rc})')
    print(json.dumps({'output': out, 'cover': os.path.splitext(out)[0] + '_cover.png', 'duration_s': round(total, 2), 'scenes': len(scenes), 'qa_dir': a.qa_dir or None}, ensure_ascii=False))


if __name__ == '__main__':
    main()
