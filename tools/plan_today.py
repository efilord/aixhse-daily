#!/usr/bin/env python3
"""Print what this run must produce: key, type, theme and the next unused expert topic.

  python3 tools/plan_today.py am            # Tehran date, morning slot
  python3 tools/plan_today.py pm --date 2026-12-04
"""
import argparse, datetime as dt, json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ROOT, fa_date, slot_key, tehran_today  # noqa: E402


def history():
    p = os.path.join(ROOT, 'content', 'history.jsonl')
    if not os.path.exists(p):
        return []
    return [json.loads(l) for l in open(p, encoding='utf-8') if l.strip()]


def plan(slot, d):
    cfg = json.load(open(os.path.join(ROOT, 'config', 'topics.json'), encoding='utf-8'))
    wd = d.weekday(); hist = history(); used = [h.get('topic_id') for h in hist]
    out = {'key': slot_key(d, slot), 'date': d.isoformat(), 'date_fa': fa_date(d), 'slot': slot}
    if any(h.get('key') == out['key'] for h in hist):
        out.update(already_published=True, rule='This key is already published. Stop here and report; do not rebuild it.')
        return out
    if slot == 'am':
        recent = [u for h in hist[-40:] for u in h.get('sources', [])]
        out.update(type='news', recent_source_urls=recent,
                   rule='Verified HSE news from the last 30 days (aixhse-news-live-kit domains). Never repeat a URL in recent_source_urls.')
        return out
    if wd == 4:
        week = [h for h in hist if h.get('type') == 'reel'][-6:]
        out.update(type='quiz', base_on=[{'topic_id': h['topic_id'], 'title': h['title']} for h in week],
                   rule='One expert multiple-choice question built on a fact already verified this week (or re-verify a new one).')
        return out
    day = cfg['days'][str(wd)]
    if wd == 2 and d.isocalendar()[1] % 2 == 0:
        day = cfg['days']['management']
    pool = day['topics']
    count = {t['id']: used.count(t['id']) for t in pool}
    nxt = min(pool, key=lambda t: (count[t['id']], pool.index(t)))
    out.update(type='reel', theme=day['theme'], series=day['series'], color=day['color'], topic=nxt,
               rule='Expert-level 30-40 s reel. Verify every number against topic.check sources in this session.')
    return out


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('slot', choices=['am', 'pm']); ap.add_argument('--date')
    a = ap.parse_args()
    d = dt.date.fromisoformat(a.date) if a.date else tehran_today()
    print(json.dumps(plan(a.slot, d), ensure_ascii=False, indent=1))
