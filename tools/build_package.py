#!/usr/bin/env python3
"""Validate a draft (news | reel | quiz), render its media and write a broadcast package.

  python3 tools/build_package.py drafts/2026-11-30-am.json            -> out/2026-11-30-am/
  python3 tools/build_package.py drafts/2026-11-30-am.json --check     (validate only)

The package folder holds package.json + media; tools/publish.py adds it to the rolling `outbox` branch.
The n8n broadcast workflow reads  <mirror>/outbox/<key>/package.json  50 minutes before send time.
"""
import argparse, datetime as dt, json, os, re, shutil, subprocess, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ROOT, brand, buttons, caption_footer, fa, fa_date, links, slot_key  # noqa: E402
from theme import resolve as theme_resolve  # noqa: E402

FORBIDDEN = re.compile(r'(لیارا|متیس|liara|metis)', re.I)
SECRET = re.compile(r'(\b\d{6,12}:[A-Za-z0-9_-]{25,}\b|sk-[A-Za-z0-9]{20,}|AIza[0-9A-Za-z_-]{30,}|ghp_[A-Za-z0-9]{30,})')
LETTERS = ['الف', 'ب', 'ج', 'د']
LIMITS = {'title': 110, 'chip': 40, 'point': 130, 'question': 170, 'option': 70, 'explain': 600, 'source_label': 70}
CAPTION_MAX = 1024


class Bad(Exception):
    pass


def need(cond, msg):
    if not cond:
        raise Bad(msg)


def check_common(dr):
    need(dr.get('type') in ('news', 'reel', 'quiz'), 'type must be news | reel | quiz')
    need(dr.get('slot') in ('am', 'pm', 'od'), 'slot must be am | pm | od (on-demand)')
    dt.date.fromisoformat(dr.get('date', ''))
    if dr['slot'] == 'od':
        need(re.fullmatch(r'\d{4}-\d{2}-\d{2}-r\d{6}', str(dr.get('key', ''))) and dr['key'][:10] == dr['date'],
             'on-demand drafts need "key": "<date>-rHHMMSS" exactly as given in the request')
    v = dr.get('verify') or {}
    need(v.get('status') == 'verified', 'only verify.status == "verified" may be published (rule: no unverified facts)')
    srcs = dr.get('sources') or []
    need(srcs, 'at least one source is required')
    for s in srcs:
        need(str(s.get('u', '')).startswith('https://'), f'source link must be https: {s}')
        need(s.get('ok') is True, f'source not confirmed open/matching (ok must be true): {s.get("u")}')
    blob = json.dumps(dr, ensure_ascii=False)
    need(not FORBIDDEN.search(blob), 'draft mentions a forbidden provider name')
    need(not SECRET.search(blob), 'draft contains something that looks like an API key or token')


def lim(name, text, key=None):
    need(text and len(text) <= LIMITS[key or name], f'{name} missing or longer than {LIMITS[key or name]} chars ({len(text or "")})')


def fit_caption(parts, footer):
    """parts: list of (text, droppable). Drop optional parts from the end until it fits."""
    while True:
        cap = '\n'.join(p for p, _ in parts) + '\n' + footer
        if len(cap) <= CAPTION_MAX:
            return cap
        for i in range(len(parts) - 1, -1, -1):
            if parts[i][1]:
                parts.pop(i); break
        else:
            lines = footer.split('\n')
            ti = next((i for i, l in enumerate(lines) if l.startswith('#')), None)
            tags = lines[ti].split(' ') if ti is not None else []
            if len(tags) > 3:  # last resort: drop trailing hashtags, keep the signature
                lines[ti] = ' '.join(tags[:-1]); footer = '\n'.join(lines); continue
            raise Bad(f'caption is {len(cap)} chars (> {CAPTION_MAX}); shorten the text')


def build_news(dr, d, out):
    from render_card import render_news
    lim('title', dr.get('title')); lim('chip', dr.get('chip')); lim('source_label', dr.get('source_label'))
    need(2 <= len(dr.get('points', [])) <= 3, 'news needs 2-3 points')
    for p in dr['points']:
        lim('point', p)
    render_news(dr, os.path.join(out, 'card.png'), dr['_theme'])
    kicker = dr.get('kicker', 'خبر روز HSE')
    main_src = dr['sources'][0]['u']
    parts = [(f'📰 {kicker} | {fa_date(d)}', False), ('', False), (fa(dr['title']), False), ('', False)]
    parts += [(f'▫️ {fa(p)}', False) for p in dr['points']]
    parts += [('', False), (f'🔎 منبع: {fa(dr["source_label"])}', False), (main_src, True)]
    cap = fit_caption(parts, caption_footer('news', dr.get('tags', [])))
    media = {'kind': 'photo', 'file': 'card.png'}
    return cap, media, None


def build_reel(dr, d, out):
    from common import brand as _b
    b = _b(); spec = dict(dr['spec'])
    spec.update({'lang': 'fa', 'persian_digits': True, 'handle': b['bot_handle'], 'brand': b['site'], 'theme': dr['_theme']})
    sc = [s for s in spec['scenes'] if s.get('type') != 'brand']
    need(5 <= len(sc) <= 9, 'reel needs 5-9 content scenes')
    need(sc[0]['type'] == 'hook', 'first scene must be a hook')
    stats = [s for s in sc if s['type'] == 'stat']
    for s in stats:
        need(s.get('source'), 'every stat scene needs an on-screen source')
    sc.append({'type': 'brand', 'title': b['on_image']['reel_end_title'], 'subtitle': b['on_image']['reel_end_sub'],
               'subtitle_emoji': b['on_image'].get('tagline_emoji', ''), 'handle_emoji': b['on_image'].get('handle_emoji', ''),
               'site_intro': b['on_image'].get('site_intro', ''), 'slogan': b.get('slogan', {}).get('text', ''), 'site_intro_emoji': b['on_image'].get('site_intro_emoji', ['', '']),
               'handle': b['bot_handle'], 'site': b['site'], 'dur': 4.6})
    spec['scenes'] = sc
    dur = sum(float(s.get('dur', 4)) for s in sc)
    need(24 <= dur <= 62, f'reel length {dur:.1f}s is outside 24-62 s')
    sp = os.path.join(out, 'spec.json'); json.dump(spec, open(sp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    qa = os.path.join(out, 'qa')
    r = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'render_reel.py'), sp, '-o', os.path.join(out, 'reel.mp4'),
                        '--qa-dir', qa], capture_output=True, text=True)
    need(r.returncode == 0, 'reel render failed: ' + r.stderr[-800:])
    warn = [l for l in r.stderr.splitlines() if l.startswith('WARNING')]
    need(not warn, 'fix renderer warnings first:\n' + '\n'.join(warn))
    os.replace(os.path.join(out, 'reel_cover.png'), os.path.join(out, 'cover.png'))
    subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-i', os.path.join(out, 'cover.png'), '-vf', 'scale=320:-2',
                    '-q:v', '4', os.path.join(out, 'thumb.jpg')], check=True)
    pr = json.loads(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'stream=codec_name,width,height:format=duration',
                                    '-of', 'json', os.path.join(out, 'reel.mp4')], capture_output=True, text=True).stdout)
    v = [s for s in pr['streams'] if s.get('width')][0]
    need((v['width'], v['height'], v['codec_name']) == (1080, 1920, 'h264'), f'unexpected video stream {v}')
    size = os.path.getsize(os.path.join(out, 'reel.mp4'))
    need(size < 19 * 1024 * 1024, f'reel is {size / 1e6:.1f} MB; keep under 19 MB for Bale')
    c = dr['caption']
    parts = [(f'🎬 آموزش تخصصی HSE | {fa(dr.get("series", ""))}'.rstrip(' |'), False), ('', False), (fa(c['hook']), False), ('', False)]
    parts += [(f'✅ {fa(x)}', False) for x in c['lines'][:4]]
    if c.get('cta'):
        parts += [('', False), (fa(c['cta']), False)]
    parts += [('', False), ('📚 منبع: ' + '؛ '.join(fa(s['t']) for s in dr['sources'][:3]), True)]
    cap = fit_caption(parts, caption_footer('reel', dr.get('tags', [])))
    media = {'kind': 'video', 'file': 'reel.mp4', 'cover': 'cover.png', 'thumb': 'thumb.jpg',
             'duration': int(round(float(pr['format']['duration']))), 'width': 1080, 'height': 1920}
    return cap, media, None


def build_quiz(dr, d, out):
    from render_card import render_quiz
    lim('question', dr.get('question'))
    ops = dr.get('options', [])
    need(3 <= len(ops) <= 4, 'quiz needs 3-4 options')
    for o in ops:
        lim('option', o)
    need(isinstance(dr.get('correct'), int) and 0 <= dr['correct'] < len(ops), 'correct must be the 0-based index of the right option')
    lim('explain', dr.get('explain')); lim('source_label', dr.get('source_label'))
    qid = dr.get('qid') or (dr['key'].replace('-', '') if dr.get('slot') == 'od' else d.strftime('%Y%m%d'))
    need(re.fullmatch(r'[a-z0-9]{4,16}', qid), 'qid must be 4-16 lowercase letters/digits')
    render_quiz(dr, os.path.join(out, 'card.png'), dr['_theme'])
    kicker = dr.get('kicker') or ('آزمونک جمعه' if d.weekday() == 4 else 'آزمونک HSE')
    parts = [(f'🧠 {kicker} | {fa_date(d)}', False), ('', False), (fa(dr['question']), False), ('', False)]
    parts += [(f'{LETTERS[i]}) {fa(o)}', False) for i, o in enumerate(ops)]
    parts += [('', False), ('👇 گزینهٔ درست را با دکمه‌های زیر انتخاب کن؛ پاسخ و توضیح کامل همان لحظه برایت می‌آید.', False)]
    cap = fit_caption(parts, caption_footer('quiz', dr.get('tags', [])))
    right = LETTERS[dr['correct']]
    quiz = {'qid': qid, 'correct': dr['correct'], 'n': len(ops),
            'ok': fa(f'✅ آفرین! پاسخ درست: گزینهٔ «{right}»\n\n{dr["explain"]}\n\n🔎 منبع: {dr["source_label"]}'),
            'bad': fa(f'❌ این گزینه درست نیست. پاسخ درست: گزینهٔ «{right}» — {ops[dr["correct"]]}\n\n{dr["explain"]}\n\n🔎 منبع: {dr["source_label"]}')}
    for k in ('ok', 'bad'):
        need(len(quiz[k]) <= 1500, f'quiz {k} reply too long')
    media = {'kind': 'photo', 'file': 'card.png'}
    return cap, media, quiz


def build(path, check_only=False):
    dr = json.load(open(path, encoding='utf-8'))
    check_common(dr)
    d = dt.date.fromisoformat(dr['date']); key = dr['key'] if dr['slot'] == 'od' else slot_key(d, dr['slot'])
    out = os.path.join(ROOT, 'out', key)
    try:
        dr['_theme'] = theme_resolve(dr, key)
    except ValueError as e:
        raise Bad(str(e))
    if os.path.isdir(out):
        shutil.rmtree(out)
    os.makedirs(out)
    cap, media, quiz = {'news': build_news, 'reel': build_reel, 'quiz': build_quiz}[dr['type']](dr, d, out)
    kb = buttons(d, dr['slot'], dr['type'])
    if quiz:
        kb = [[{'text': LETTERS[i], 'callback_data': f'quiz_{quiz["qid"]}_{i}'} for i in range(quiz['n'])][::-1]] + kb
    pkg = {'v': 1, 'key': key, 'date': dr['date'], 'slot': dr['slot'], 'type': dr['type'],
           'media': media, 'caption': cap, 'buttons': kb, 'quiz': quiz,
           'links': links(d, dr['slot'], dr['type']),
           'admin_summary': fa(dr.get('title') or dr.get('topic') or dr.get('question', ''))[:200],
           'sources': [{'t': s.get('t', ''), 'u': s['u']} for s in dr['sources']],
           'theme': {'mode': dr['_theme']['mode'], 'palette': dr['_theme']['palette']},
           'generated_at': dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')}
    need(not SECRET.search(json.dumps(pkg, ensure_ascii=False)), 'package contains a secret-looking string')
    json.dump(pkg, open(os.path.join(out, 'package.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    shutil.copy(path, os.path.join(out, 'draft.json'))
    if check_only:
        print(json.dumps({'ok': True, 'key': key, 'caption_chars': len(cap)}, ensure_ascii=False))
    else:
        print(json.dumps({'ok': True, 'key': key, 'dir': out, 'caption_chars': len(cap), 'media': media}, ensure_ascii=False))
    return out


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('draft'); ap.add_argument('--check', action='store_true')
    a = ap.parse_args()
    try:
        build(a.draft, a.check)
    except Bad as e:
        print(json.dumps({'ok': False, 'error': str(e)}, ensure_ascii=False)); sys.exit(2)
