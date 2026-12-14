"""Shared helpers: brand config, Jalali dates, Persian digits, tracked links, captions."""
import datetime as _dt
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT_DIR = os.path.join(ROOT, 'fonts')
FA_DIGITS = str.maketrans('0123456789', '۰۱۲۳۴۵۶۷۸۹')
TEHRAN = _dt.timezone(_dt.timedelta(hours=3, minutes=30))  # Iran has no DST since 2022
JALALI_MONTHS = ['فروردین', 'اردیبهشت', 'خرداد', 'تیر', 'مرداد', 'شهریور',
                 'مهر', 'آبان', 'آذر', 'دی', 'بهمن', 'اسفند']
WEEKDAYS_FA = ['دوشنبه', 'سه‌شنبه', 'چهارشنبه', 'پنجشنبه', 'جمعه', 'شنبه', 'یکشنبه']  # date.weekday() order


def brand():
    with open(os.path.join(ROOT, 'config', 'brand.json'), encoding='utf-8') as f:
        return json.load(f)


def fa(text):
    """Persian digits and separators; keeps @handles, URLs and standard codes (ISO 45001, 29 CFR 1926.502) in Latin."""
    s = str(text)
    std = r'\b(?:ISO|IEC|NFPA|ANSI|OSHA|EN|BS|API|ASME|NIOSH|ASSP|CSA|UL|IOSH|NEBOSH|ILO|WHO|IEEE|DIN)(?:/[A-Z]+)?\s?[0-9][0-9A-Za-z.:/\-]*(?:\s[0-9][0-9.()A-Za-z]*)?'
    cfr = r'\b(?:OSHA\s)?\d+\s?CFR\s?[0-9][0-9.()a-zA-Z]*'
    sec = r'\b(?:Table|Article|Section|Annex|Appendix|Clause|Part|Subpart)\s[0-9A-Z][0-9.()A-Za-z]*'
    keep = r'(@\w+|https?://\S+|' + cfr + '|' + std + '|' + sec + r'|\b[A-Za-z][A-Za-z0-9.\-]*\d[A-Za-z0-9.\-]*\b)'

    def conv(seg):
        seg = re.sub(r'(?<=\d)\.(?=\d)', '٫', seg)
        seg = re.sub(r'(?<=\d),(?=\d{3})', '٬', seg)
        return seg.translate(FA_DIGITS)
    out, last = [], 0
    for m in re.finditer(keep, s):
        out.append(conv(s[last:m.start()])); out.append(m.group(0)); last = m.end()
    out.append(conv(s[last:]))
    return ''.join(out)


def to_jalali(gy, gm, gd):
    """Gregorian -> Jalali (standard arithmetic algorithm)."""
    g_d_m = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]
    gy2 = gy + 1 if gm > 2 else gy
    days = 355666 + (365 * gy) + ((gy2 + 3) // 4) - ((gy2 + 99) // 100) + ((gy2 + 399) // 400) + gd + g_d_m[gm - 1]
    jy = -1595 + (33 * (days // 12053)); days %= 12053
    jy += 4 * (days // 1461); days %= 1461
    if days > 365:
        jy += (days - 1) // 365; days = (days - 1) % 365
    jm = 1 + days // 31 if days < 186 else 7 + (days - 186) // 30
    jd = 1 + (days % 31 if days < 186 else (days - 186) % 30)
    return jy, jm, jd


def fa_date(d, weekday=True):
    jy, jm, jd = to_jalali(d.year, d.month, d.day)
    s = f'{jd} {JALALI_MONTHS[jm - 1]} {jy}'
    if weekday:
        s = WEEKDAYS_FA[d.weekday()] + ' ' + s
    return fa(s)


def tehran_today():
    return _dt.datetime.now(TEHRAN).date()


def slot_key(d, slot):
    return f'{d.isoformat()}-{slot}'


def links(d, slot, ptype):
    b = brand(); ymd = d.strftime('%Y%m%d')
    utm = b['utm'].format(ymd=ymd, slot=slot, type=ptype)
    start = b['start_param'].format(ymd=ymd, slot=slot, type=ptype)
    return {'site': f"{b['site_url']}?{utm}", 'bot': f"{b['bot_link']}?start={start}", 'start_param': start}


def buttons(d, slot, ptype):
    b, L = brand(), links(d, slot, ptype)
    return [[{'text': b['buttons']['bot'], 'url': L['bot']}],
            [{'text': b['buttons']['site'], 'url': L['site']}]]


def caption_footer(ptype, extra_tags=()):
    b = brand()
    tags = b['hashtags']['base'] + b['hashtags'].get(ptype, []) + [t for t in extra_tags if t]
    seen, uniq = set(), []
    for t in tags:
        t = t if t.startswith('#') else '#' + t
        if t not in seen:
            seen.add(t); uniq.append(t)
    sig = '\n'.join(b.get('caption_signature', []))
    return '\n'.join(b['caption_footer']) + '\n' + ' '.join(uniq[:8]) + ('\n\n' + sig if sig else '')


def hexrgb(h):
    h = h.lstrip('#'); return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
