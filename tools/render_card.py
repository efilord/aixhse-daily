#!/usr/bin/env python3
"""Render a 1080x1350 branded card (news or quiz) from a draft JSON.

  python3 tools/render_card.py news  draft.json -o card.png
  python3 tools/render_card.py quiz  draft.json -o card.png

Uses the same typography, ISO 3864 colours and footer as the reel renderer.
"""
import argparse, datetime as dt, json, os, sys
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import render_reel as rr                     # noqa: E402  (Typo, icon, stripes, pill, COLORS)
from common import fa, fa_date, brand        # noqa: E402

W, H = 1080, 1350
M = 72                                       # side margin
CW = W - 2 * M                               # content width
from theme import on                           # noqa: E402
BG, FG, MUTED, DARK, COLORS = rr.BG, rr.FG, rr.MUTED, rr.DARK, rr.COLORS
PANEL, BODY, GRID, LINE, WHITE = rr.PANEL, rr.BODY, rr.GRID, rr.LINE, rr.WHITE


def apply_theme(t):
    """Light/dark mode + content palette (see tools/theme.py). The footer CTA block stays dark in both modes."""
    global BG, FG, MUTED, PANEL, BODY, GRID, LINE
    rr.set_theme(t)
    BG, FG, MUTED, PANEL, BODY, GRID, LINE = rr.BG, rr.FG, rr.MUTED, rr.PANEL, rr.BODY, rr.GRID, rr.LINE
LETTERS = ['الف', 'ب', 'ج', 'د']


def base(acc):
    im = Image.new('RGB', (W, H), BG)
    glow = Image.new('RGBA', (W, H), (0, 0, 0, 0)); g = ImageDraw.Draw(glow)
    for r in range(700, 0, -40):
        g.ellipse([-r, -r // 2, r, r * 1.3], fill=acc + (int((40 if rr.MODE == 'dark' else 26) * (1 - r / 700)),))
    im.paste(glow, (0, 0), glow)
    d = ImageDraw.Draw(im)
    for x in range(0, W, 54):
        d.line([(x, 0), (x, H)], fill=GRID)
    for y in range(0, H, 54):
        d.line([(0, y), (W, y)], fill=GRID)
    im.paste(rr.stripes(W, 22, rr.ACCENT), (0, 0))
    im.paste(rr.stripes(W, 22, rr.ACCENT), (0, H - 22))
    return im


def footer(ty, b):
    """CTA panel, two columns: bot (tagline + 🎖️handle🎖️) on the right, site (intro + URL) on the left."""
    oi = b['on_image']; pw = CW; pad = 26; colw = (pw - 3 * pad) // 2
    tag = rr.lead(ty.block(oi['cta_line'], 30, True, COLORS['warning'], maxw=colw - 50), oi.get('tagline_emoji', ''), 38, rtl=True)
    hp = rr.flank(rr.pill(ty, b['bot_handle'], 44, WHITE, COLORS['mandatory'], COLORS['warning'], padx=28, pady=10), oi.get('handle_emoji', ''), 50, gap=10)
    se = oi.get('site_intro_emoji') or ['', '']
    intro = (rr.symline(ty, oi['site_intro'], 34, WHITE, COLORS['warning']) if rr.has_symbols(oi.get('site_intro', ''))
             else rr.ends(ty.block(oi.get('site_intro', ''), 30, True, WHITE, maxw=colw - 90), se[0], se[1], 38, rtl=True))
    sp = rr.pill(ty, b['site'], 38, WHITE, COLORS['safe'], None, padx=26, pady=10)
    cols = []
    for top, bot in ((tag, hp), (intro, sp)):
        for im in (top, bot):
            if im.width > colw:
                r = colw / im.width; im2 = im.resize((colw, int(im.height * r)), Image.LANCZOS)
                if im is top: top = im2
                else: bot = im2
        cols.append((top, bot))
    toph = max(c[0].height for c in cols); both = max(c[1].height for c in cols)
    sg = rr.slogan(b.get('slogan', {}).get('text', ''), 28, COLORS['warning'])   # owner slogan, sits on the frame like a legend
    top0 = (sg.height // 2) if sg is not None else 0
    ph = pad + toph + 18 + both + pad
    p = Image.new('RGBA', (pw, ph + top0), (0, 0, 0, 0)); d = ImageDraw.Draw(p)
    d.rounded_rectangle([0, top0, pw - 1, top0 + ph - 1], radius=34, fill=(12, 12, 12, 245), outline=COLORS['warning'], width=5)
    d.line([(pw // 2, top0 + pad), (pw // 2, top0 + ph - pad)], fill=(60, 60, 60), width=2)
    if sg is not None:
        lx = (pw - sg.width) // 2
        d.rounded_rectangle([lx - 18, 0, lx + sg.width + 18, sg.height], radius=sg.height // 2, fill=(12, 12, 12, 255))
        p.alpha_composite(sg, (lx, 0))
    for k, (top, bot) in enumerate(cols):
        x0 = pw - pad - colw if k == 0 else pad
        p.alpha_composite(top, (x0 + (colw - top.width) // 2, top0 + pad + (toph - top.height) // 2))
        p.alpha_composite(bot, (x0 + (colw - bot.width) // 2, top0 + pad + toph + 18 + (both - bot.height) // 2))
    return p


def header(ty, kicker, kick_fill, kick_fg, date_txt):
    hd = Image.new('RGBA', (CW, 96), (0, 0, 0, 0))
    f = ty.font(40, True); kw = int(f.getlength(kicker, **ty.kw))
    k = Image.new('RGBA', (kw + 64, 80), (0, 0, 0, 0)); kd = ImageDraw.Draw(k)
    kd.rounded_rectangle([0, 0, k.width - 1, 79], radius=40, fill=kick_fill)
    kd.text((k.width / 2, 42), kicker, font=f, fill=kick_fg, anchor='mm', **ty.kw)
    hd.alpha_composite(k, (CW - k.width, 8))
    dt_im = ty.block(date_txt, 32, False, MUTED, maxw=CW - k.width - 30, align='center')
    hd.alpha_composite(dt_im, (0, 26))
    return hd


def side_block(ty, text, size, bold, color, maxw):
    return ty.block(text, size, bold, color, maxw=maxw, align='side', spacing=1.4)


def fit_stack(items, top, bottom):
    total = sum(im.height + gap for im, gap in items)
    return total <= bottom - top, total


def render_news(draft, out, theme=None):
    apply_theme(theme)
    b = brand(); ty = rr.Typo(True, '')
    acc = rr.ACCENT; ink = rr.ink(acc)
    d = dt.date.fromisoformat(draft['date'])
    im = base(acc)
    im.paste(hd := header(ty, draft.get('kicker') or 'خبر روز HSE', acc, on(acc), fa_date(d)), (M, 46), hd)
    foot = footer(ty, b); fy = H - 22 - 26 - foot.height
    im.paste(foot, (M, fy), foot)
    top, bottom = 160, fy - 26
    for tsize, bsize in [(66, 40), (60, 38), (56, 36), (52, 34), (48, 32)]:
        items = []
        chip = side_block(ty, fa(draft['chip']), 34, True, ink, CW)
        items.append((chip, 14))
        items.append((side_block(ty, fa(draft['title']), tsize, True, FG, CW), 24))
        if draft.get('stat'):
            st = draft['stat']; box = Image.new('RGBA', (CW, 10), (0, 0, 0, 0))
            vs = 92
            while vs > 52 and ty.font(vs, True).getlength(fa(st['value']), **ty.kw) > CW * 0.52:
                vs -= 4
            v = ty.block(fa(st['value']), vs, True, ink, maxw=int(CW * 0.55), align='center')
            lb = side_block(ty, fa(st['label']), 34, False, FG, CW - v.width - 70)
            bh = max(v.height, lb.height) + 40
            box = Image.new('RGBA', (CW, bh), (0, 0, 0, 0)); bd = ImageDraw.Draw(box)
            bd.rounded_rectangle([0, 0, CW - 1, bh - 1], radius=26, fill=PANEL + (255,), outline=acc, width=3)
            box.alpha_composite(v, (30, (bh - v.height) // 2)); box.alpha_composite(lb, (CW - lb.width - 30, (bh - lb.height) // 2))
            items.append((box, 24))
        for pt in draft['points'][:3]:
            tb = side_block(ty, fa(pt), bsize, False, BODY, CW - 56)
            row = Image.new('RGBA', (CW, tb.height), (0, 0, 0, 0)); rd = ImageDraw.Draw(row)
            cy = int(bsize * 0.72); s = 11
            rd.polygon([(CW - 14, cy - s), (CW - 14 + s, cy), (CW - 14, cy + s), (CW - 14 - s, cy)], fill=ink)
            row.alpha_composite(tb, (CW - 46 - tb.width, 0))
            items.append((row, 14))
        src = side_block(ty, fa('منبع: ' + draft['source_label']), 28, False, MUTED, CW)
        items.append((src, 0))
        ok, total = fit_stack(items, top, bottom)
        if ok:
            break
    else:
        sys.exit(f'news card: text too long ({total}px > {bottom - top}px). Shorten title/points.')
    y = top + max(0, (bottom - top - total) // 3)
    for it, gap in items:
        im.paste(it, (M + CW - it.width, y), it); y += it.height + gap
    im.save(out, optimize=True)
    return out


def render_quiz(draft, out, theme=None):
    apply_theme(theme)
    b = brand(); ty = rr.Typo(True, '')
    acc = rr.ACCENT
    d = dt.date.fromisoformat(draft['date'])
    im = base(acc)
    im.paste(hd := header(ty, draft.get('kicker') or ('آزمونک جمعه' if d.weekday() == 4 else 'آزمونک HSE'), acc, on(acc), fa_date(d)), (M, 46), hd)
    foot = footer(ty, b); fy = H - 22 - 26 - foot.height
    im.paste(foot, (M, fy), foot)
    top, bottom = 160, fy - 26
    for qsize, osize in [(58, 40), (54, 38), (50, 36), (46, 34)]:
        items = [(side_block(ty, fa(draft.get('chip', 'سؤال تخصصی این هفته')), 34, True, rr.ink(acc), CW), 14),
                 (side_block(ty, fa(draft['question']), qsize, True, FG, CW), 30)]
        for i, op in enumerate(draft['options'][:4]):
            tb = side_block(ty, fa(op), osize, False, FG, CW - 150)
            rh = max(tb.height + 34, 96)
            row = Image.new('RGBA', (CW, rh), (0, 0, 0, 0)); rd = ImageDraw.Draw(row)
            rd.rounded_rectangle([0, 0, CW - 1, rh - 1], radius=24, fill=PANEL + (255,), outline=LINE, width=2)
            badge = Image.new('RGBA', (76, 76), (0, 0, 0, 0)); bd = ImageDraw.Draw(badge)
            bd.ellipse([0, 0, 75, 75], fill=acc)
            bd.text((38, 40), LETTERS[i], font=ty.font(30 if len(LETTERS[i]) > 1 else 36, True), fill=on(acc), anchor='mm', **ty.kw)
            row.alpha_composite(badge, (CW - 76 - 18, (rh - 76) // 2))
            row.alpha_composite(tb, (CW - 76 - 40 - tb.width, (rh - tb.height) // 2 + 4))
            items.append((row, 16))
        items.append((side_block(ty, 'گزینهٔ درست را با دکمه‌های زیر همین پیام انتخاب کن', 30, False, MUTED, CW), 0))
        ok, total = fit_stack(items, top, bottom)
        if ok:
            break
    else:
        sys.exit(f'quiz card: text too long ({total}px > {bottom - top}px). Shorten question/options.')
    y = top + max(0, (bottom - top - total) // 3)
    for it, gap in items:
        im.paste(it, (M + CW - it.width, y), it); y += it.height + gap
    im.save(out, optimize=True)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('kind', choices=['news', 'quiz']); ap.add_argument('draft'); ap.add_argument('-o', '--out', required=True)
    a = ap.parse_args()
    draft = json.load(open(a.draft, encoding='utf-8'))
    (render_news if a.kind == 'news' else render_quiz)(draft, a.out)
    print(a.out)


if __name__ == '__main__':
    main()
